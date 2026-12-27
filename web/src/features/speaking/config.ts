/**
 * Feature flag controlling whether the full Speaking practice experience
 * or the "Meet Lua — Coming Soon" experience is served at `/speaking`.
 *
 * Keep disabled in production until the AI Speaking feature is ready.
 * Set `NEXT_PUBLIC_SPEAKING_ENABLED=true` to restore the existing
 * self-paced Speaking implementation (`web/src/features/speaking/page.tsx`).
 */
export function isSpeakingEnabled(): boolean {
  return process.env.NEXT_PUBLIC_SPEAKING_ENABLED === 'true';
}
