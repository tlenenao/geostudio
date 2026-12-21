-- Banc agentique (GEO-13) : tables de démonstration rejouées avant chaque tâche.
DROP TABLE IF EXISTS incidents CASCADE;
DROP TABLE IF EXISTS points_interet CASCADE;
CREATE TABLE points_interet (
    id SERIAL PRIMARY KEY, categorie VARCHAR(100), nom VARCHAR(255), score NUMERIC(3, 1),
    geom GEOMETRY(POINT, 4326)
);
CREATE TABLE incidents (
    id SERIAL PRIMARY KEY, categorie VARCHAR(100),
    severite INTEGER CHECK (severite BETWEEN 1 AND 5),
    date_incident TIMESTAMPTZ DEFAULT '2026-11-01T00:00:00Z', geom GEOMETRY(POINT, 4326)
);
INSERT INTO incidents (categorie, severite, date_incident, geom)
SELECT (ARRAY['voirie', 'eclairage', 'proprete', 'securite'])[1 + (i % 4)],
       1 + (i % 5),
       TIMESTAMPTZ '2026-11-01T00:00:00Z' + i * INTERVAL '1 day',
       ST_SetSRID(ST_MakePoint(2.30 + i * 0.01, 48.80 + i * 0.005), 4326)
FROM generate_series(0, 19) AS i;
INSERT INTO points_interet (categorie, nom, score, geom)
SELECT (ARRAY['musee', 'parc', 'gare'])[1 + (i % 3)], 'POI ' || i, 2.5 + (i % 5) * 0.5,
       ST_SetSRID(ST_MakePoint(2.33 + i * 0.01, 48.85 + i * 0.004), 4326)
FROM generate_series(0, 11) AS i;
