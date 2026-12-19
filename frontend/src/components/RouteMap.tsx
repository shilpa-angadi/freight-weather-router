import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { PathLayer, ScatterplotLayer } from "@deck.gl/layers";
import { RISK_RGB } from "../risk";
import type { Checkpoint, Route, WeatherVariable } from "../types";

// Flattened corridor forecast: one Float32Array per variable, laid out as
// [pointIndex * stride + hourIndex] (brief section 8). The slider changes only
// hourIndex; the accessor reads the typed array, so no data is rebuilt.
export interface HeatField {
  points: [number, number][];
  stride: number;
  wind: Float32Array;
  rain: Float32Array;
  snow: Float32Array;
}

interface Props {
  routes: Route[];
  recommendedIndex: number;
  selectedRouteIndex: number;
  heat: HeatField | null;
  variable: WeatherVariable;
  hourIndex: number;
  onPickCheckpoint: (routeIndex: number, checkpoint: Checkpoint) => void;
}

const BASEMAP = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";

// Sequential intensity ramp (pale -> amber -> red -> deep red), not a rainbow.
const RAMP: [number, [number, number, number]][] = [
  [0, [232, 238, 244]],
  [0.33, [255, 210, 77]],
  [0.66, [215, 48, 31]],
  [1, [127, 0, 0]],
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function rampColor(t: number): [number, number, number] {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < RAMP.length; i += 1) {
    if (x <= RAMP[i][0]) {
      const [t0, c0] = RAMP[i - 1];
      const [t1, c1] = RAMP[i];
      const f = (x - t0) / (t1 - t0 || 1);
      return [lerp(c0[0], c1[0], f), lerp(c0[1], c1[1], f), lerp(c0[2], c1[2], f)];
    }
  }
  return RAMP[RAMP.length - 1][1];
}

function intensity(variable: WeatherVariable, v: number): number {
  if (variable === "wind") return v / 60;
  if (variable === "rain") return v / 1.0;
  return v / 3.0; // snow
}

export default function RouteMap({
  routes,
  recommendedIndex,
  selectedRouteIndex,
  heat,
  variable,
  hourIndex,
  onPickCheckpoint,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const fittedKey = useRef<string>("");

  // Init once. The map lives for the lifetime of the app, so it is created a
  // single time and not torn down: removing it on React StrictMode's throwaway
  // dev remount leaves the recreated map with a stalled render loop (camera
  // updates stop painting). The guard keeps exactly one instance.
  useEffect(() => {
    if (!container.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      style: BASEMAP,
      center: [-98, 39.5],
      zoom: 3.5,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const overlay = new MapboxOverlay({ interleaved: false, layers: [] });
    map.addControl(overlay);
    mapRef.current = map;
    overlayRef.current = overlay;
  }, []);

  // Fit to the combined route geometry when the plan changes (not on slider
  // moves). Deferred until the style is loaded: on the first plan after page
  // load fitBounds is otherwise dropped and the map stays zoomed out.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || routes.length === 0) return;
    const key = routes.map((r) => r.index).join("-") + ":" + routes[0]?.geometry.length;
    if (fittedKey.current === key) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const r of routes) {
      for (const [lon, lat] of r.geometry) bounds.extend([lon, lat]);
    }
    if (bounds.isEmpty()) return;
    map.fitBounds(bounds, { padding: 60, duration: 600 });
    fittedKey.current = key;
  }, [routes, recommendedIndex]);

  // Rebuild layers. Cheap: data references are stable, only triggers change.
  useEffect(() => {
    const overlay = overlayRef.current;
    if (!overlay) return;

    const heatLayer =
      heat &&
      new ScatterplotLayer<[number, number]>({
        id: "corridor-heat",
        data: heat.points,
        getPosition: (d) => d,
        getFillColor: (_, info) => {
          const arr = variable === "wind" ? heat.wind : variable === "rain" ? heat.rain : heat.snow;
          const value = arr[info!.index * heat.stride + hourIndex] ?? 0;
          const t = intensity(variable, value);
          const [r, g, b] = rampColor(t);
          return [r, g, b, 60 + t * 180];
        },
        radiusUnits: "pixels",
        getRadius: 26,
        radiusMinPixels: 10,
        stroked: false,
        pickable: false,
        updateTriggers: { getFillColor: [variable, hourIndex] },
      });

    const pathLayers = routes.map(
      (route) =>
        new PathLayer<Route>({
          id: `route-${route.index}`,
          data: [route],
          getPath: (r) => r.geometry,
          getColor:
            route.index === selectedRouteIndex
              ? [31, 58, 95, 255]
              : route.index === recommendedIndex
                ? [31, 58, 95, 180]
                : [120, 132, 150, 120],
          getWidth: route.index === selectedRouteIndex || route.index === recommendedIndex ? 6 : 3,
          widthUnits: "pixels",
          capRounded: true,
          jointRounded: true,
          pickable: false,
        }),
    );

    const checkpointData = routes.flatMap((route) =>
      route.checkpoints.map((c) => ({ routeIndex: route.index, c })),
    );
    const checkpointLayer = new ScatterplotLayer<{ routeIndex: number; c: Checkpoint }>({
      id: "checkpoints",
      data: checkpointData,
      getPosition: (d) => [d.c.lon, d.c.lat],
      getFillColor: (d) => {
        const [r, g, b] = RISK_RGB[d.c.risk];
        return [r, g, b, d.c.low_confidence ? 110 : 235];
      },
      getLineColor: [255, 255, 255, 230],
      lineWidthMinPixels: 1,
      stroked: true,
      getRadius: (d) => (d.routeIndex === selectedRouteIndex ? 6 : 4),
      radiusUnits: "pixels",
      radiusMinPixels: 3,
      pickable: true,
      onClick: (info) => {
        if (info.object) onPickCheckpoint(info.object.routeIndex, info.object.c);
      },
      updateTriggers: { getRadius: [selectedRouteIndex] },
    });

    const restData = routes.flatMap((route) =>
      route.rest_stops.map((s) => ({ routeIndex: route.index, s })),
    );
    const restLayer = new ScatterplotLayer<{ routeIndex: number; s: Route["rest_stops"][number] }>({
      id: "rest-stops",
      data: restData,
      getPosition: (d) => [d.s.lon, d.s.lat],
      getFillColor: [26, 31, 41, 255],
      getLineColor: [255, 255, 255, 255],
      lineWidthMinPixels: 2,
      stroked: true,
      getRadius: 7,
      radiusUnits: "pixels",
      radiusMinPixels: 5,
      pickable: false,
    });

    overlay.setProps({
      layers: [heatLayer, ...pathLayers, checkpointLayer, restLayer].filter(Boolean),
    });
  }, [routes, recommendedIndex, selectedRouteIndex, heat, variable, hourIndex, onPickCheckpoint]);

  return <div ref={container} style={{ position: "absolute", inset: 0 }} aria-hidden />;
}
