import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import type { LatLngBoundsExpression } from 'leaflet';
import { Layers, Maximize2, Minimize2, Search } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import { LegalDisclaimerBanner, LoadingSpinner, PageHeader } from '../components/UI';
import { formatArea, humanizeLabel } from '../utils/format';

const SATELLITE_URL =
  import.meta.env.VITE_SATELLITE_TILE_URL ||
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';

const FitBoundsHelper: React.FC<{ geoData: GeoJSON.FeatureCollection | null }> = ({ geoData }) => {
  const map = useMap();
  const fittedRef = useRef(false);
  useEffect(() => {
    if (fittedRef.current || !geoData || !geoData.features.length) return;
    let minLat = 90,
      maxLat = -90,
      minLon = 180,
      maxLon = -180;
    geoData.features.forEach((f) => {
      const b = f.properties?.bbox;
      if (b) {
        minLat = Math.min(minLat, b.miny);
        maxLat = Math.max(maxLat, b.maxy);
        minLon = Math.min(minLon, b.minx);
        maxLon = Math.max(maxLon, b.maxx);
      }
    });
    if (minLat < maxLat && minLon < maxLon) {
      const bounds: LatLngBoundsExpression = [
        [minLat, minLon],
        [maxLat, maxLon],
      ];
      map.fitBounds(bounds, { padding: [36, 36] });
      fittedRef.current = true;
    }
  }, [geoData, map]);
  return null;
};

const CursorCoords: React.FC<{ onMove: (lat: number, lon: number) => void }> = ({ onMove }) => {
  useMapEvents({
    mousemove(e) {
      onMove(e.latlng.lat, e.latlng.lng);
    },
  });
  return null;
};

export const GISMonitoringPage: React.FC = () => {
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const [parcels, setParcels] = useState<GeoJSON.FeatureCollection | null>(null);
  const [zones, setZones] = useState<GeoJSON.FeatureCollection | null>(null);
  const [buildings, setBuildings] = useState<GeoJSON.FeatureCollection | null>(null);
  const [cases, setCases] = useState<GeoJSON.FeatureCollection | null>(null);
  const [loading, setLoading] = useState(true);
  const [basemap, setBasemap] = useState<'osm' | 'satellite'>('osm');
  const [fullscreen, setFullscreen] = useState(false);
  const [search, setSearch] = useState('');
  const [districtFilter, setDistrictFilter] = useState('ALL');
  const [coords, setCoords] = useState<{ lat: number; lon: number }>({ lat: 12.9708, lon: 77.5875 });

  const [layers, setLayers] = useState({
    governmentLand: true,
    publicLand: true,
    protectedZones: true,
    detectedBuildings: true,
    newBuildings: true,
    potentialEncroachments: true,
    verifiedCases: true,
    heatmap: false,
  });

  useEffect(() => {
    const load = async () => {
      try {
        const [p, z, b, c] = await Promise.all([
          api.get('/parcels/geojson/all'),
          api.get('/parcels/restricted-zones'),
          api.get('/detection/buildings/geojson'),
          api.get('/encroachment/cases/geojson'),
        ]);
        setParcels(p.data);
        setZones(z.data);
        setBuildings(b.data);
        setCases(c.data);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const districts = useMemo(() => {
    const s = new Set<string>();
    parcels?.features.forEach((f) => {
      if (f.properties?.district) s.add(String(f.properties.district));
    });
    return ['ALL', ...Array.from(s).sort()];
  }, [parcels]);

  const filteredParcels = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!parcels) return null;
    const term = search.trim().toLowerCase();
    return {
      type: 'FeatureCollection',
      features: parcels.features.filter((f) => {
        const p = f.properties || {};
        if (districtFilter !== 'ALL' && p.district !== districtFilter) return false;
        if (
          term &&
          !`${p.parcel_code} ${p.name} ${p.district} ${p.locality}`.toLowerCase().includes(term)
        ) {
          return false;
        }
        const cat = String(p.ownership_category || '').toUpperCase();
        if (cat === 'PUBLIC_LAND' && !layers.publicLand) return false;
        if ((cat === 'GOVERNMENT_LAND' || cat === 'FOREST_AREA' || cat === 'PROTECTED_ZONE') && !layers.governmentLand)
          return false;
        return true;
      }),
    };
  }, [parcels, search, districtFilter, layers.governmentLand, layers.publicLand]);

  const filteredBuildings = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!buildings) return null;
    return {
      type: 'FeatureCollection',
      features: buildings.features.filter((f) => {
        const st = String(f.properties?.change_status || '').toUpperCase();
        if (st === 'NEW') return layers.newBuildings;
        return layers.detectedBuildings;
      }),
    };
  }, [buildings, layers.detectedBuildings, layers.newBuildings]);

  const filteredCases = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!cases) return null;
    return {
      type: 'FeatureCollection',
      features: cases.features.filter((f) => {
        const st = String(f.properties?.status || '').toUpperCase();
        if (st === 'VERIFIED') return layers.verifiedCases;
        return layers.potentialEncroachments;
      }),
    };
  }, [cases, layers.potentialEncroachments, layers.verifiedCases]);

  const toggleFullscreen = async () => {
    if (!document.fullscreenElement && containerRef.current) {
      await containerRef.current.requestFullscreen().catch(() => {});
      setFullscreen(true);
    } else if (document.fullscreenElement) {
      await document.exitFullscreen().catch(() => {});
      setFullscreen(false);
    }
  };

  if (loading) return <LoadingSpinner label="Initializing GIS spatial layers..." />;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Interactive GIS Monitoring"
        subtitle="Inspect fictional demo land parcels, building footprints, restricted zones, and computed overlap polygons."
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => setBasemap(basemap === 'osm' ? 'satellite' : 'osm')}
              className="tw-btn-secondary"
            >
              <Layers className="h-4 w-4" />
              Basemap: {basemap === 'osm' ? 'Street (OSM)' : 'Satellite'}
            </button>
            <button onClick={toggleFullscreen} className="tw-btn-secondary">
              {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
              {fullscreen ? 'Exit' : 'Fullscreen'}
            </button>
          </div>
        }
      />

      <LegalDisclaimerBanner compact />

      <div ref={containerRef} className="grid grid-cols-1 gap-4 xl:grid-cols-4">
        {/* Control Panel */}
        <div className="tw-card flex flex-col gap-4 p-4 xl:col-span-1">
          <div>
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400">
              Search Parcels
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                className="tw-input pl-9"
                placeholder="Code, name, locality..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400">
              District Filter
            </label>
            <select
              className="tw-select w-full"
              value={districtFilter}
              onChange={(e) => setDistrictFilter(e.target.value)}
            >
              {districts.map((d) => (
                <option key={d} value={d}>
                  {d === 'ALL' ? 'All Districts' : d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Map Layers
            </div>
            <div className="space-y-2 text-xs">
              {[
                { key: 'governmentLand', label: 'Government / Forest Land', color: '#10b981' },
                { key: 'publicLand', label: 'Public Land', color: '#3b82f6' },
                { key: 'protectedZones', label: 'Protected Zones', color: '#a855f7' },
                { key: 'detectedBuildings', label: 'Existing / Modified Buildings', color: '#94a3b8' },
                { key: 'newBuildings', label: 'Newly Detected Structures', color: '#f97316' },
                { key: 'potentialEncroachments', label: 'Potential Encroachments', color: '#ef4444' },
                { key: 'verifiedCases', label: 'Verified Cases', color: '#14b8a6' },
                { key: 'heatmap', label: 'Risk Intensity Heatmap', color: '#f43f5e' },
              ].map((l) => (
                <label
                  key={l.key}
                  className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-navy-900/60 px-2.5 py-2 hover:border-slate-700"
                >
                  <span className="flex items-center gap-2 text-slate-200">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: l.color }} />
                    {l.label}
                  </span>
                  <input
                    type="checkbox"
                    checked={layers[l.key as keyof typeof layers]}
                    onChange={(e) =>
                      setLayers((prev) => ({ ...prev, [l.key]: e.target.checked }))
                    }
                    className="accent-emerald-500"
                  />
                </label>
              ))}
            </div>
          </div>

          <div className="mt-auto rounded-lg border border-slate-800 bg-navy-900 p-3 text-xs">
            <div className="font-semibold text-slate-300">Cursor Coordinates (WGS84)</div>
            <div className="mt-1 font-mono text-emerald-400">
              {coords.lat.toFixed(6)}, {coords.lon.toFixed(6)}
            </div>
            <div className="mt-2 text-[11px] text-slate-500">
              All sample records are explicitly fictional DEMO MODE geometries.
            </div>
          </div>
        </div>

        {/* Map Canvas */}
        <div className="tw-card relative h-[620px] overflow-hidden xl:col-span-3">
          <MapContainer
            center={[12.9708, 77.5875]}
            zoom={16}
            className="h-full w-full"
            scrollWheelZoom
          >
            {basemap === 'osm' ? (
              <TileLayer
                attribution="&copy; OpenStreetMap contributors"
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
            ) : (
              <TileLayer
                attribution="Imagery &copy; Esri / configured satellite provider"
                url={SATELLITE_URL}
              />
            )}
            <FitBoundsHelper geoData={parcels} />
            <CursorCoords onMove={(lat, lon) => setCoords({ lat, lon })} />

            {layers.protectedZones && zones && (
              <GeoJSON
                key="zones"
                data={zones}
                style={{ color: '#a855f7', weight: 1.5, dashArray: '5 5', fillColor: '#a855f7', fillOpacity: 0.08 }}
                onEachFeature={(feat, layer) => {
                  const p = feat.properties || {};
                  layer.bindPopup(
                    `<div class="text-xs"><strong>${p.zone_code}</strong><br/>${p.name}<br/>Type: ${humanizeLabel(p.zone_type)}<br/>Restriction: ${p.restriction_level}/100</div>`
                  );
                }}
              />
            )}

            {filteredParcels && (
              <GeoJSON
                key={`parcels-${districtFilter}-${search}-${layers.governmentLand}-${layers.publicLand}`}
                data={filteredParcels}
                style={(feat) => {
                  const p = feat?.properties || {};
                  const isUnverified = p.verification_status === 'UNVERIFIED';
                  const cat = String(p.ownership_category || '');
                  const color = isUnverified
                    ? '#94a3b8'
                    : cat === 'PUBLIC_LAND'
                    ? '#3b82f6'
                    : '#10b981';
                  return { color, weight: 2.5, fillColor: color, fillOpacity: 0.16 };
                }}
                onEachFeature={(feat, layer) => {
                  const p = feat.properties || {};
                  layer.bindPopup(
                    `<div class="text-xs space-y-1">
                      <div class="font-bold text-emerald-400">${p.parcel_code}</div>
                      <div>${p.name}</div>
                      <div>Category: ${humanizeLabel(p.ownership_category)}</div>
                      <div>Area: ${formatArea(p.area_sqm)} (${p.projected_crs})</div>
                      <div>Status: ${humanizeLabel(p.verification_status)}</div>
                      ${p.is_demo ? '<div class="text-orange-400 font-semibold">DEMO MODE (Fictional)</div>' : ''}
                    </div>`
                  );
                }}
              />
            )}

            {filteredBuildings && (
              <GeoJSON
                key={`bld-${layers.detectedBuildings}-${layers.newBuildings}`}
                data={filteredBuildings}
                style={(feat) => {
                  const isNew = feat?.properties?.change_status === 'NEW';
                  const color = isNew ? '#f97316' : '#94a3b8';
                  return { color, weight: 1.5, fillColor: color, fillOpacity: isNew ? 0.5 : 0.35 };
                }}
                onEachFeature={(feat, layer) => {
                  const p = feat.properties || {};
                  layer.bindPopup(
                    `<div class="text-xs space-y-1">
                      <div class="font-bold text-orange-400">${p.building_code}</div>
                      <div>${p.label}</div>
                      <div>Area: ${Math.round(p.area_sqm || 0)} m²</div>
                      <div>Status: ${p.change_status} · Conf: ${Math.round((p.confidence || 0) * 100)}%</div>
                      <div>Source: ${p.source}</div>
                    </div>`
                  );
                }}
              />
            )}

            {filteredCases && (
              <GeoJSON
                key={`cases-${layers.potentialEncroachments}-${layers.verifiedCases}`}
                data={filteredCases}
                style={(feat) => {
                  const isVerified = feat?.properties?.status === 'VERIFIED';
                  const color = isVerified ? '#14b8a6' : '#ef4444';
                  return { color, weight: 2.5, fillColor: color, fillOpacity: 0.65 };
                }}
                onEachFeature={(feat, layer) => {
                  const p = feat.properties || {};
                  const div = document.createElement('div');
                  div.className = 'text-xs space-y-1';
                  div.innerHTML = `
                    <div class="font-bold text-red-400">${p.case_code} (${p.risk_category})</div>
                    <div>Parcel: ${p.parcel_code} · Bldg: ${p.building_code}</div>
                    <div>Overlap: ${Number(p.overlap_area_sqm || 0).toFixed(1)} m² (${Number(p.overlap_percentage || 0).toFixed(1)}%)</div>
                    <div>Risk Score: ${Number(p.risk_score || 0).toFixed(1)}/100</div>
                    <div class="text-orange-300 italic">Indicator only — verify manually</div>
                  `;
                  const btn = document.createElement('button');
                  btn.textContent = 'Open Case Details →';
                  btn.className = 'mt-1 text-emerald-400 font-semibold hover:underline';
                  btn.onclick = () => navigate(`/cases/${feat.id}`);
                  div.appendChild(btn);
                  layer.bindPopup(div);
                }}
              />
            )}

            {layers.heatmap &&
              cases?.features.map((f) => {
                const p = f.properties || {};
                const lat = Number(p.centroid_lat);
                const lon = Number(p.centroid_lon);
                const risk = Number(p.risk_score || 0);
                if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
                return (
                  <CircleMarker
                    key={`hm-${f.id}`}
                    center={[lat, lon]}
                    radius={14 + risk * 0.22}
                    pathOptions={{
                      color: 'transparent',
                      fillColor: risk >= 80 ? '#ef4444' : risk >= 60 ? '#f97316' : '#facc15',
                      fillOpacity: 0.28,
                    }}
                  >
                    <Popup>
                      <div className="text-xs">
                        <strong>{p.case_code}</strong>: Risk {risk.toFixed(1)}/100
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
          </MapContainer>

          {/* Map Legend */}
          <div className="absolute bottom-4 left-4 z-[400] rounded-lg border border-slate-700 bg-navy-900/90 px-3 py-2 text-[11px] backdrop-blur-sm">
            <div className="mb-1 font-semibold text-slate-200">Legend</div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-slate-300">
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Govt Land</span>
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-blue-500" /> Public Land</span>
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-orange-500" /> New Structure</span>
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-red-500" /> Potential Overlap</span>
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-teal-500" /> Verified Case</span>
              <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm bg-slate-400" /> Unverified</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
