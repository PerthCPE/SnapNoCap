/**
 * SnapNoCap Private Session Gallery — Cloudflare Worker (Zero Sleep, Free Edge)
 *
 * Security model:
 * - Google Drive folders & files stay 100% PRIVATE (no public sharing).
 * - Every QR URL is HMAC-SHA256 signed: /s/<folderId>/<sig>
 * - File proxy /f/<folderId>/<sig>/<fileId>/<filename> verifies BOTH:
 *     1. Valid constant-time HMAC signature for <folderId>
 *     2. <fileId> actually belongs to <folderId> (or its `photos` subfolder) — zero IDOR!
 *
 * Required Worker Secrets (set via `wrangler secret put`):
 *   - GDRIVE_CLIENT_ID
 *   - GDRIVE_CLIENT_SECRET
 *   - GDRIVE_REFRESH_TOKEN
 *   - HMAC_SECRET
 */

let cachedAccessToken = null;
let cachedTokenExpiresAt = 0;

function hexFromBuffer(buf) {
  const bytes = new Uint8Array(buf);
  let out = "";
  for (let i = 0; i < bytes.length; i++) {
    out += bytes[i].toString(16).padStart(2, "0");
  }
  return out;
}

function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) {
    return false;
  }
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

async function computeHmacSig(secret, folderId) {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sigBuf = await crypto.subtle.sign("HMAC", key, enc.encode(folderId));
  return hexFromBuffer(sigBuf).slice(0, 24);
}

async function verifySessionSig(env, folderId, sig) {
  if (!env.HMAC_SECRET || !folderId || !sig) return false;
  if (!/^[a-zA-Z0-9_-]{8,128}$/.test(folderId)) return false;
  if (!/^[a-f0-9]{24}$/.test(sig)) return false;
  const expected = await computeHmacSig(env.HMAC_SECRET, folderId);
  return timingSafeEqual(expected, sig);
}

async function getGoogleAccessToken(env) {
  const now = Date.now();
  if (cachedAccessToken && now < cachedTokenExpiresAt - 60_000) {
    return cachedAccessToken;
  }
  const body = new URLSearchParams({
    client_id: env.GDRIVE_CLIENT_ID,
    client_secret: env.GDRIVE_CLIENT_SECRET,
    refresh_token: env.GDRIVE_REFRESH_TOKEN,
    grant_type: "refresh_token",
  });
  const resp = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  if (!resp.ok) {
    const detail = await resp.text();
    throw new Error(`Google OAuth token refresh failed (${resp.status}): ${detail}`);
  }
  const data = await resp.json();
  cachedAccessToken = data.access_token;
  cachedTokenExpiresAt = now + (Number(data.expires_in || 3500) * 1000);
  return cachedAccessToken;
}

async function listFolderChildren(token, folderId) {
  const q = encodeURIComponent(`'${folderId}' in parents and trashed = false`);
  const fields = encodeURIComponent("files(id,name,mimeType,size)");
  const url = `https://www.googleapis.com/drive/v3/files?q=${q}&fields=${fields}&orderBy=name&pageSize=100&supportsAllDrives=true&includeItemsFromAllDrives=true`;
  const resp = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!resp.ok) {
    throw new Error(`Drive list failed (${resp.status})`);
  }
  const data = await resp.json();
  return data.files || [];
}

async function getFileMeta(token, fileId) {
  const fields = encodeURIComponent("id,name,mimeType,parents,trashed");
  const url = `https://www.googleapis.com/drive/v3/files/${encodeURIComponent(fileId)}?fields=${fields}&supportsAllDrives=true`;
  const resp = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!resp.ok) return null;
  return resp.json();
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderGalleryHtml({ folderId, sig, framedFile, gifFile, photos }) {
  const baseFileUrl = (f, download = false) =>
    `/f/${encodeURIComponent(folderId)}/${encodeURIComponent(sig)}/${encodeURIComponent(f.id)}/${encodeURIComponent(f.name)}${download ? "?download=1" : ""}`;

  const framedSection = framedFile
    ? `
    <section class="card">
      <div class="card-title">รูปกรอบดิจิทัลของคุณ</div>
      <img class="hero-img" src="${baseFileUrl(framedFile)}" alt="Framed Photo" />
      <a class="btn btn-pink" href="${baseFileUrl(framedFile, true)}" download="${escapeHtml(framedFile.name)}">บันทึกรูปกรอบดิจิทัล</a>
    </section>`
    : "";

  const gifSection = gifFile
    ? `
    <section class="card">
      <div class="card-title">วิดีโอเบื้องหลัง (BTS GIF 1.4x)</div>
      <img class="hero-img" src="${baseFileUrl(gifFile)}" alt="BTS GIF" />
      <a class="btn btn-blue" href="${baseFileUrl(gifFile, true)}" download="${escapeHtml(gifFile.name)}">บันทึก BTS GIF</a>
    </section>`
    : "";

  const photoCards = photos
    .map(
      (p, idx) => `
      <div class="photo-item">
        <img src="${baseFileUrl(p)}" alt="Photo ${idx + 1}" loading="lazy" />
        <a class="btn btn-small" href="${baseFileUrl(p, true)}" download="${escapeHtml(p.name)}">โหลดรูป #${idx + 1}</a>
      </div>`
    )
    .join("");

  const photosSection = photos.length
    ? `
    <section class="card">
      <div class="card-title">รูปเดี่ยวทั้งหมด (${photos.length} รูป)</div>
      <div class="photo-grid">${photoCards}</div>
    </section>`
    : "";

  return `<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SnapNoCap Photo Booth</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Mali:wght@500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #e6f2fc;
      --card: #fffdf9;
      --ink: #3e3b56;
      --muted: #687a99;
      --pink: #f7b5c8;
      --blue: #dcecfc;
      --border: #d6e4f2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 20px 16px 40px;
      background: var(--bg);
      color: var(--ink);
      font-family: "Mali", system-ui, -apple-system, sans-serif;
    }
    .wrap { max-width: 560px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 18px; }
    h1 { margin: 0 0 6px; font-size: 32px; font-weight: 700; }
    .sub { margin: 0; font-size: 14px; color: var(--muted); }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 18px;
      margin-bottom: 16px;
      box-shadow: 0 6px 20px rgba(62, 59, 86, 0.08);
      text-align: center;
    }
    .card-title { font-size: 18px; font-weight: 700; margin-bottom: 12px; }
    .hero-img {
      display: block;
      max-width: 100%;
      max-height: 68vh;
      margin: 0 auto 14px;
      border-radius: 12px;
      box-shadow: 0 4px 14px rgba(62, 59, 86, 0.10);
    }
    .btn {
      display: inline-block;
      text-decoration: none;
      color: var(--ink);
      font-weight: 700;
      font-size: 16px;
      padding: 13px 26px;
      border-radius: 14px;
      transition: filter 0.12s ease;
    }
    .btn:active { filter: brightness(0.95); }
    .btn-pink { background: var(--pink); width: 100%; }
    .btn-blue { background: var(--blue); width: 100%; }
    .btn-small {
      background: #ffffff;
      border: 1px solid var(--border);
      font-size: 13px;
      padding: 8px 10px;
      width: 100%;
      margin-top: 8px;
    }
    .photo-grid {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
    }
    .photo-item {
      background: #f4f8fd;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 8px;
    }
    .photo-item img {
      width: 100%;
      aspect-ratio: 4 / 3;
      object-fit: cover;
      border-radius: 10px;
      display: block;
    }
    footer {
      text-align: center;
      font-size: 12px;
      color: var(--muted);
      margin-top: 12px;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>SnapNoCap</h1>
      <p class="sub">กดปุ่มด้านล่าง หรือแตะค้างที่รูปเพื่อบันทึกลงมือถือได้เลย</p>
    </header>
    ${framedSection}
    ${gifSection}
    ${photosSection}
    <footer>เก็บความทรงจำไว้นะ • ลิงก์นี้เข้าถึงได้เฉพาะเซสชันของคุณเท่านั้น</footer>
  </div>
</body>
</html>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    // Health check endpoint (zero sleep on Cloudflare Workers)
    if (path === "/" || path === "/health") {
      return new Response(JSON.stringify({ status: "ok", service: "snapnocap-gallery" }), {
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }

    // 1) Session gallery page: GET /s/<folderId>/<sig>
    const sessionMatch = path.match(/^\/s\/([a-zA-Z0-9_-]+)\/([a-f0-9]{24})\/?$/);
    if (sessionMatch) {
      const [, folderId, sig] = sessionMatch;
      if (!(await verifySessionSig(env, folderId, sig))) {
        return new Response("Forbidden: invalid session link", { status: 403 });
      }
      try {
        const token = await getGoogleAccessToken(env);
        const topFiles = await listFolderChildren(token, folderId);

        const framedFile = topFiles.find((f) => f.name === "framed.jpg") || null;
        const gifFile = topFiles.find((f) => f.name.endsWith(".gif")) || null;
        const photosFolder = topFiles.find(
          (f) => f.name === "photos" && f.mimeType === "application/vnd.google-apps.folder"
        );

        let photos = [];
        if (photosFolder) {
          const rawPhotos = await listFolderChildren(token, photosFolder.id);
          photos = rawPhotos.filter((f) => f.mimeType && f.mimeType.startsWith("image/"));
        }

        const html = renderGalleryHtml({ folderId, sig, framedFile, gifFile, photos });
        return new Response(html, {
          headers: {
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "private, max-age=120",
          },
        });
      } catch (err) {
        return new Response(`Gallery unavailable: ${err.message}`, { status: 502 });
      }
    }

    // 2) Private file stream proxy: GET /f/<folderId>/<sig>/<fileId>/<filename>
    const fileMatch = path.match(/^\/f\/([a-zA-Z0-9_-]+)\/([a-f0-9]{24})\/([a-zA-Z0-9_-]+)\/([^/]+)$/);
    if (fileMatch) {
      const [, folderId, sig, fileId, rawFilename] = fileMatch;
      if (!(await verifySessionSig(env, folderId, sig))) {
        return new Response("Forbidden", { status: 403 });
      }
      try {
        const token = await getGoogleAccessToken(env);
        const meta = await getFileMeta(token, fileId);
        if (!meta || meta.trashed) {
          return new Response("Not found", { status: 404 });
        }

        // Strict IDOR check: file MUST be inside <folderId> or its `photos` subfolder
        const parents = meta.parents || [];
        let allowed = parents.includes(folderId);
        if (!allowed && parents.length > 0) {
          const parentMeta = await getFileMeta(token, parents[0]);
          if (parentMeta && (parentMeta.parents || []).includes(folderId)) {
            allowed = true;
          }
        }
        if (!allowed) {
          return new Response("Forbidden: file outside session scope", { status: 403 });
        }

        const dlUrl = `https://www.googleapis.com/drive/v3/files/${encodeURIComponent(fileId)}?alt=media&supportsAllDrives=true`;
        const driveResp = await fetch(dlUrl, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!driveResp.ok) {
          return new Response("Failed to fetch file", { status: 502 });
        }

        const headers = new Headers();
        headers.set("Content-Type", meta.mimeType || "application/octet-stream");
        headers.set("Cache-Control", "public, max-age=86400");
        if (url.searchParams.get("download") === "1") {
          const safeName = decodeURIComponent(rawFilename).replace(/["\r\n]/g, "");
          headers.set("Content-Disposition", `attachment; filename="SnapNoCap_${safeName}"`);
        }

        return new Response(driveResp.body, { status: 200, headers });
      } catch (err) {
        return new Response(`Stream error: ${err.message}`, { status: 502 });
      }
    }

    return new Response("Not found", { status: 404 });
  },
};
