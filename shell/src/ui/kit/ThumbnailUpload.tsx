// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { t } from "../../i18n";
import "../../i18n/domains/map";

export const MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024;
// REV-443 : le cœur type la vignette par ses octets et refuse tout le reste (SVG compris).
const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/gif", "image/webp"];

export function ThumbnailUpload({
  onUpload,
  pending,
}: {
  onUpload: (file: File) => void;
  pending?: boolean;
}) {
  const [error, setError] = useState<string | null>(null);

  function onChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setError(t("thumbnailUpload.notAnImageError"));
      return;
    }
    if (file.size > MAX_THUMBNAIL_BYTES) {
      setError(t("thumbnailUpload.tooLargeError"));
      return;
    }
    setError(null);
    onUpload(file);
  }

  return (
    <div className="flex flex-col gap-1 text-sm text-ink">
      <label className="flex flex-col gap-1">
        Miniature
        <input
          type="file"
          accept={ACCEPTED_TYPES.join(",")}
          disabled={pending}
          onChange={onChange}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
