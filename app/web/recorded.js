// Stands in for the server in the static demo: answers the app's /api calls from recorded.json, with each agent
// event at its recorded time. The page is written by `python -m dvp_copilot.export_demo <folder>`.
(() => {
  const real = window.fetch.bind(window);
  const data = real("recorded.json").then((r) => {
    if (!r.ok) throw new Error(`recorded.json: HTTP ${r.status}`);
    return r.json();
  });
  data.catch((e) => fail(`The recorded runs did not load (${e.message}). Reload the page to try again.`));
  const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
  let demo = null;

  function fail(message) {
    const p = document.createElement("p");
    p.className = "problem";
    p.textContent = message;
    document.getElementById("log").prepend(p);
  }
  if (!document.createElement("canvas").getContext("webgl2"))
    fail("This browser cannot show the 3D viewer (WebGL 2 is off), so the demo will not run here. The video on the portfolio page shows the same checks.");

  window.fetch = async (url, options) => {
    if (!String(url).startsWith("/api/")) return real(url, options);
    const { info, runs } = await data;
    if (url === "/api/info") return Response.json(info);
    const body = JSON.parse(options.body);
    if (url === "/api/new") { demo = body.demo; return Response.json({ ok: true }); }
    const events = runs[demo][info.demos[demo].messages.indexOf(body.text)];
    const enc = new TextEncoder();
    return new Response(new ReadableStream({
      async start(c) {
        let t = 0;
        for (const [at, event] of events) {
          await sleep(at - t);
          t = at;
          c.enqueue(enc.encode(JSON.stringify(event) + "\n"));
        }
        c.close();
      },
    }));
  };
})();
