export interface HourBucket {
  hour: number;
  label: string;
  count: number;
}

export function formatHour(hour: number): string {
  return `${hour % 12 || 12} ${hour < 12 ? 'AM' : 'PM'}`;
}

/**
 * Count joins per local hour. Covers the opening hours ("HH:MM[:SS]"), widened
 * to include any join outside them. Overnight hours show the whole day.
 */
export function hourlyJoins(joinedAt: string[], opens = '09:00', closes = '17:00'): HourBucket[] {
  const counts = new Array<number>(24).fill(0);
  joinedAt.forEach((at) => counts[new Date(at).getHours()]++);

  const [openHour] = opens.split(':').map(Number);
  const [closeHour, closeMinute] = closes.split(':').map(Number);
  let first = openHour;
  let last = closeMinute > 0 ? closeHour : closeHour - 1;
  if (closes <= opens) {
    first = 0;
    last = 23;
  }
  counts.forEach((count, hour) => {
    if (count > 0) {
      first = Math.min(first, hour);
      last = Math.max(last, hour);
    }
  });

  return Array.from({ length: Math.max(1, last - first + 1) }, (_, i) => {
    const hour = first + i;
    return { hour, label: formatHour(hour), count: counts[hour] };
  });
}
