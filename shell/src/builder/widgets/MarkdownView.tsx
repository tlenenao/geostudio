// SPDX-License-Identifier: Apache-2.0
// Chargé à la demande (marked + DOMPurify, ~150 Ko) : seules les apps à texte riche le paient.
import { sanitizeMarkdown } from "./sanitizeMarkdown";

export default function MarkdownView({ markdown }: { markdown: string }) {
  return (
    <div
      className="prose max-w-none text-text"
      dangerouslySetInnerHTML={{ __html: sanitizeMarkdown(markdown) }}
    />
  );
}
