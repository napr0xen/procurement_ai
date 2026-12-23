// Static demo: answers /api calls from fixtures.json; nothing can be changed.
const real = window.fetch.bind(window);
const data = real("fixtures.json").then((r) => r.json());
sessionStorage.setItem("pv-token", "demo");
window.fetch = async (url, options = {}) => {
  if (!String(url).startsWith("/api/")) return real(url, options);
  const hit = (await data)[`${options.method || "GET"} ${url}`];
  if (!hit) return new Response(JSON.stringify({ detail: "Not available in this static demo. Run the app locally to use it." }), { status: 400 });
  return new Response(Uint8Array.from(atob(hit.body), (c) => c.charCodeAt(0)), { headers: { "Content-Type": hit.type } });
};
addEventListener("DOMContentLoaded", () => {
  const p = document.createElement("p");
  p.style.cssText = "margin:0;padding:8px 16px;text-align:center;border-bottom:1px solid";
  p.innerHTML = 'Static demo with synthetic data: nothing can be changed or uploaded. <a style="text-decoration:underline" href="https://github.com/napr0xen/procurement_ai">Run the real app</a>';
  document.body.prepend(p);
});
