'use client';

import { useEffect } from 'react';
import { captureAttributionFromLocation, isAttributionEnabled } from '@/lib/analytics/client';

/**
 * Mounts silently in the root layout to capture first-party UTM parameters on arrival.
 * Performs zero work and zero network requests when attribution flag is disabled.
 */
export function AnalyticsBootstrap() {
  useEffect(() => {
    if (!isAttributionEnabled()) return;
    captureAttributionFromLocation();
  }, []);
  return null;
}
