// SPDX-License-Identifier: Apache-2.0
import { useItemClient } from "../api/hooks";
import { ConvertedUploadButton } from "./ConvertedUploadButton";

export function RasterUploadButton(props: {
  onUploaded: (itemId: string) => void;
  pollIntervalMs?: number;
}) {
  const client = useItemClient();
  return (
    <ConvertedUploadButton
      {...props}
      i18nPrefix="rasterUpload"
      accept=".tif,.tiff,image/tiff"
      presign={(n, ty, s) => client.presignRasterUpload(n, ty, s)}
      create={(b) => client.createRasterUpload(b)}
      getJob={(id) => client.getRasterUploadJob(id)}
    />
  );
}
