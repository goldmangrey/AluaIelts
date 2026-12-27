import { SpeakingComingSoon } from '@/features/speaking/coming-soon';
import { isSpeakingEnabled } from '@/features/speaking/config';
import { SpeakingPage } from '@/features/speaking/page';

export const metadata = {
  title: 'Speaking — Coming Soon',
  description:
    'Meet Lua, your AI Speaking Partner for IELTS. Currently in development and arriving in a future Alua Study update.',
};

export default function Page() {
  return isSpeakingEnabled() ? <SpeakingPage /> : <SpeakingComingSoon />;
}
