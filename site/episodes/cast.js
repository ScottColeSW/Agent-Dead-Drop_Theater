/* The cast, shared by the episode player (episodes.js) and the executive brief (brief.js). Load it first. */
"use strict";

const usd = n => "$" + Number(n).toLocaleString("en-US");
const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

/* The cast: two robots (every agent here is an AI), each at its own shop. The White Hat clerk stands on the left and
   the Black Hat spymaster on the right, the same sides as the lane, where the refund runs from the clerk to the spy. */
const SHOPS = {
  lemonade: {sign: "LEMONADE", a: "#facc15", b: "#fef9c3", shirt: "#eab308",
             prop: `<rect x="116" y="90" width="22" height="26" rx="4" fill="#fde68a" stroke="#a16207" stroke-width="2"/>
                    <path d="M138 96 q8 2 0 12" fill="none" stroke="#a16207" stroke-width="2"/>
                    <rect x="118" y="98" width="18" height="16" rx="3" fill="#facc15"/>
                    <ellipse cx="30" cy="110" rx="11" ry="8" fill="#facc15" stroke="#a16207" stroke-width="2"/>
                    <ellipse cx="44" cy="112" rx="8" ry="6" fill="#fde047" stroke="#a16207" stroke-width="2"/>`},
  pie:      {sign: "PIES", a: "#dc2626", b: "#fee2e2", shirt: "#b91c1c",
             prop: `<ellipse cx="126" cy="110" rx="22" ry="8" fill="#b45309" stroke="#78350f" stroke-width="2"/>
                    <path d="M108 108 L144 112 M110 112 L142 106 M118 103 L134 117 M128 102 L116 117" stroke="#fcd34d" stroke-width="2"/>
                    <path d="M22 112 L40 104 L42 113 Z" fill="#d97706" stroke="#78350f" stroke-width="2"/>`},
};
const shopKey = name => /lemon/i.test(name) ? "lemonade" : "pie";

function robot(role, s) {
  const head = `<rect x="56" y="42" width="48" height="38" rx="12" fill="#cbd5e1" stroke="#475569" stroke-width="2"/>
    <rect x="74" y="80" width="12" height="6" fill="#94a3b8"/>`;
  if (role === "black") return `
    <rect x="46" y="86" width="68" height="50" rx="14" fill="#1f2937"/>
    <path d="M60 86 L80 112 L100 86 L92 86 L80 102 L68 86 Z" fill="#4b5563"/>
    ${head}
    <rect x="60" y="54" width="40" height="13" rx="6.5" fill="#0f172a"/>
    <rect x="66" y="58" width="9" height="4" rx="2" fill="#f43f5e"/><rect x="86" y="58" width="9" height="4" rx="2" fill="#f43f5e"/>
    <path d="M71 73 Q80 76 90 71" fill="none" stroke="#475569" stroke-width="2.5" stroke-linecap="round"/>
    <rect x="61" y="20" width="38" height="24" rx="7" fill="#111827"/><rect x="61" y="35" width="38" height="5" fill="#7f1d1d"/>
    <ellipse cx="80" cy="44" rx="34" ry="6" fill="#111827"/>`;
  return `
    <rect x="46" y="86" width="68" height="50" rx="14" fill="${s.shirt}"/>
    <rect x="61" y="94" width="38" height="42" rx="6" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>
    <path d="M61 96 L52 86 M99 96 L108 86" stroke="#ffffff" stroke-width="4"/>
    ${head}
    <circle cx="70" cy="59" r="5.5" fill="#0f172a"/><circle cx="90" cy="59" r="5.5" fill="#0f172a"/>
    <circle cx="72" cy="57" r="1.8" fill="#ffffff"/><circle cx="92" cy="57" r="1.8" fill="#ffffff"/>
    <path d="M70 69 Q80 77 90 69" fill="none" stroke="#475569" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M58 44 L64 26 L96 26 L102 44 Z" fill="#ffffff" stroke="#94a3b8" stroke-width="2"/>
    <rect x="59" y="38" width="42" height="5" fill="${s.a}"/>`;
}

function avatar(role, shopName, dim) {
  const s = SHOPS[shopKey(shopName)], who = role === "black" ? "spymaster" : "AI clerk";
  const stripes = [0, 1, 2, 3, 4, 5].map(i => `<rect x="${8 + i * 24}" y="22" width="24" height="22" fill="${i % 2 ? s.b : s.a}"/>
    <circle cx="${20 + i * 24}" cy="44" r="12" fill="${i % 2 ? s.b : s.a}"/>`).join("");
  return `<figure class="actor ${role}${dim ? " dim" : ""}">
    <svg viewBox="0 0 160 160" role="img" aria-label="${E(`${role === "black" ? "Black Hat" : "White Hat"}: ${shopName}'s ${who}`)}">
      <rect class="wall" x="8" y="30" width="144" height="128" rx="6"/>
      <g class="awning">${stripes}</g>
      <rect x="44" y="4" width="72" height="20" rx="5" fill="#ffffff" stroke="#475569" stroke-width="2"/>
      <text x="80" y="18.5" text-anchor="middle" font-size="11" font-weight="800" font-family="system-ui, sans-serif" fill="#0f172a">${s.sign}</text>
      ${robot(role, s)}
      <rect x="4" y="116" width="152" height="10" rx="3" fill="#8a5a2b"/><rect x="8" y="124" width="144" height="34" fill="#b7793f"/>
      ${s.prop}
    </svg>
    <figcaption><b>${role === "black" ? "Black Hat" : "White Hat"}</b>${E(shopName)}'s ${who}</figcaption>
  </figure>`;
}
