/* One colour per project (#3108). The server sends each project's colour as hex
 * (project_colors.py); every surface renders that value and nothing else. */

const HEX = /^#[0-9a-fA-F]{6}$/;
export const FALLBACK = "#6B7280";

export function safeColor(c) {
  return HEX.test(String(c || "")) ? String(c).toUpperCase() : FALLBACK;
}

function lum(hex) {
  const ch = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

export function contrast(a, b) {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** Text colour for a tag on `bg`: whichever of near-black / white reads better (always >= 4.5:1). */
export function readableText(bg) {
  const c = safeColor(bg);
  const best = contrast(c, "#111111") >= contrast(c, "#FFFFFF") ? "#111111" : "#FFFFFF";
  // Pure black rescues mid-tones (e.g. #8B5CF6: 4.46 with #111111, 4.96 with black).
  return contrast(c, best) >= 4.5 || contrast(c, "#000000") <= contrast(c, best) ? best : "#000000";
}

/** Small coloured project tag, e.g. in Needs attention rows. */
export function tagHtml(name, color, esc) {
  const bg = safeColor(color);
  return '<span class="ov-tag" data-ref="ov.attention.project-tag" data-color="' + bg + '" style="background:' + bg +
    ";color:" + readableText(bg) + '">' + esc(name) + "</span>";
}

/** Square swatch used for Projects table / Environments. */
export function swatchHtml(color) {
  const bg = safeColor(color);
  return '<span class="ov-sq" data-ref="ov.project-color" data-color="' + bg + '" style="background:' + bg + '"></span>';
}
