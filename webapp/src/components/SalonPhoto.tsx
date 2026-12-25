import { useState } from 'react';
import { Scissors } from 'lucide-react';
import { cn } from '@/utils/cn';

interface SalonPhotoProps {
  src?: string | null;
  alt: string;
  className?: string;
}

/** The salon's own photo, or a plain branded panel when there isn't one. */
export function SalonPhoto({ src, alt, className }: SalonPhotoProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);

  if (src && src !== failedSrc) {
    return (
      <img
        src={src}
        alt={alt}
        className={cn('w-full h-full object-cover', className)}
        onError={() => setFailedSrc(src)}
      />
    );
  }
  return (
    <div
      aria-hidden="true"
      className="w-full h-full flex items-center justify-center bg-gradient-to-br from-primary-500 to-primary-800"
    >
      <Scissors className="h-14 w-14 text-white/40" />
    </div>
  );
}
