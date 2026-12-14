// Sends www.hemantaryapanwar.com/logistics* to the Cloudflare Tunnel hostname that fronts
// the Streamlit app on the Oracle VM. Everything else on www keeps going to Vercel.
// WebSocket upgrades (Streamlit's /_stcore/stream) pass through fetch() unchanged.
export default {
  async fetch(request, env) {
    const publicUrl = new URL(request.url);

    // Never serve the app over plain HTTP.
    if (publicUrl.protocol === "http:") {
      publicUrl.protocol = "https:";
      return Response.redirect(publicUrl.toString(), 301);
    }

    const originUrl = new URL(request.url);
    originUrl.hostname = env.ORIGIN_HOST;
    const originRequest = new Request(originUrl, request);
    // Streamlit rejects WebSockets whose Origin differs from the Host it sees
    // ("disallowed Origin or Host header"). Browsers send Origin: https://www...,
    // while the tunnel delivers Host: ORIGIN_HOST, so present a same-origin request.
    if (originRequest.headers.has("Origin")) {
      originRequest.headers.set("Origin", `https://${env.ORIGIN_HOST}`);
    }
    const response = await fetch(originRequest, { redirect: "manual" });

    // Streamlit builds absolute redirects (e.g. /logistics -> /logistics/) from the host and
    // scheme it sees: http://<ORIGIN_HOST>/... Point them back at the public https address.
    const location = response.headers.get("Location");
    if (location) {
      const target = new URL(location, originUrl);
      if (target.hostname === env.ORIGIN_HOST) {
        target.protocol = "https:";
        target.hostname = publicUrl.hostname;
        target.port = "";
        const headers = new Headers(response.headers);
        headers.set("Location", target.toString());
        return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
      }
    }
    return response;
  },
};
