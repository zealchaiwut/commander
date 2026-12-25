/** Provider pill (#3107): `claude-ica` violet, `claude` orange; nothing when unknown or not running. */
export function providerPillHtml(provider, ref) {
  const r = ref || "provider.pill";
  if (provider === "ica") {
    return '<span class="chip ov-chip mono" data-ref="' + r + '" data-provider="ica" style="background:#F3E8FF;color:#6B21A8">claude-ica</span>';
  }
  if (provider === "subscription") {
    return '<span class="chip ov-chip mono" data-ref="' + r + '" data-provider="subscription" style="background:#FFEDD5;color:#9A3412">claude</span>';
  }
  return "";
}
