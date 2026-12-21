/* Project Settings — estimation "suggested" visibility (issue #3005). */

export const SUGGEST_THRESHOLD = 0.2;

/** True only when |suggested - current| / current > 20%. */
export function shouldShowSuggestion(suggested, current) {
  if (typeof suggested !== 'number' || typeof current !== 'number') return false;
  if (!Number.isFinite(suggested) || !Number.isFinite(current) || current <= 0) return false;
  return Math.abs(suggested - current) / current > SUGGEST_THRESHOLD;
}
