// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import type { GeometryIssue } from "../GeometryInput";

// Géométrie du formulaire : point lon/lat (+ fix GPS) ou ligne/polygone (GeometryInput).
// `geomKey` remonte GeometryInput quand la géométrie est remplacée de l'extérieur (reset,
// chargement d'un enregistrement).
export function useFormGeometry() {
  const [geoError, setGeoError] = useState(false);
  const [accuracy, setAccuracy] = useState<number | null>(null);
  const [geomIssue, setGeomIssue] = useState<GeometryIssue>(null);
  const [geomKey, setGeomKey] = useState(0);
  const [geometryError, setGeometryError] = useState<string | null>(null);
  const [lon, setLon] = useState<string>("");
  const [lat, setLat] = useState<string>("");
  const [loadedGeometry, setLoadedGeometry] = useState<unknown>(null);
  function locate() {
    setGeoError(false);
    if (!navigator.geolocation) return setGeoError(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLon(String(pos.coords.longitude));
        setLat(String(pos.coords.latitude));
        setAccuracy(typeof pos.coords.accuracy === "number" ? pos.coords.accuracy : null);
      },
      () => setGeoError(true),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  }
  const bumpGeomKey = () => setGeomKey((k) => k + 1);
  return {
    lon,
    lat,
    setLon,
    setLat,
    accuracy,
    setAccuracy,
    geoError,
    setGeoError,
    locate,
    geomIssue,
    setGeomIssue,
    geomKey,
    bumpGeomKey,
    geometryError,
    setGeometryError,
    loadedGeometry,
    setLoadedGeometry,
  };
}
