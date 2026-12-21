// SPDX-License-Identifier: Apache-2.0
import { useItemClient } from "../api/hooks";
import { ConvertedUploadButton } from "./ConvertedUploadButton";

export function Terrain3DUploadButton(props: {
  onUploaded: (itemId: string) => void;
  pollIntervalMs?: number;
}) {
  const client = useItemClient();
  return (
    <ConvertedUploadButton
      {...props}
      i18nPrefix="terrain3dUpload"
      accept=".tif,.tiff"
      presign={(n, ty, s) => client.presignTerrain3DUpload(n, ty, s)}
      create={(b) => client.createTerrain3DUpload(b)}
      getJob={(id) => client.getTerrain3DUploadJob(id)}
    />
  );
}
