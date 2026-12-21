// SPDX-License-Identifier: Apache-2.0
import { useRef, useState } from "react";

// État de l'enregistrement en cours d'édition : valeurs saisies, erreurs, ETag (If-Match).
export function useFormRecord() {
  const [values, setValues] = useState<Record<string, unknown>>({});
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  // ARC-04 : ETag de l'enregistrement en cours d'édition (If-Match) ; conflit = 412.
  const [etag, setEtag] = useState<string | null>(null);
  // REV-367 d : lecture de l'ETag en cours (pas de soumission sans If-Match) et champs
  // saisis par l'utilisateur (la lecture tardive ne les écrase pas).
  const [etagLoading, setEtagLoading] = useState(false);
  const editedRef = useRef<Set<string>>(new Set());
  const [conflict, setConflict] = useState(false);
  const [editingId, setEditingId] = useState<string | number | null>(null);
  return {
    values,
    setValues,
    touched,
    setTouched,
    serverErrors,
    setServerErrors,
    etag,
    setEtag,
    etagLoading,
    setEtagLoading,
    editingId,
    setEditingId,
    conflict,
    setConflict,
    editedRef,
  };
}
