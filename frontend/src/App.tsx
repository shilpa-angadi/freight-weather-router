import { useCallback, useMemo, useRef, useState } from "react";
import Alert from "@mui/material/Alert";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Divider from "@mui/material/Divider";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { ApiError, fetchCorridor, fetchPlan } from "./api";
import CheckpointPanel from "./components/CheckpointPanel";
import CheckpointTable from "./components/CheckpointTable";
import FpsMeter from "./components/FpsMeter";
import HeatmapControls from "./components/HeatmapControls";
import Legend from "./components/Legend";
import PlanForm from "./components/PlanForm";
import Recommendation from "./components/Recommendation";
import RouteCards from "./components/RouteCards";
import RouteMap, { type HeatField } from "./components/RouteMap";
import type {
  Checkpoint,
  CorridorResponse,
  PlanRequest,
  PlanResponse,
  WeatherVariable,
} from "./types";

const SHOW_FPS = new URLSearchParams(window.location.search).has("fps");

function buildHeat(corridor: CorridorResponse): HeatField {
  const stride = corridor.hours.length;
  const n = corridor.points.length;
  const wind = new Float32Array(n * stride);
  const rain = new Float32Array(n * stride);
  const snow = new Float32Array(n * stride);
  for (let p = 0; p < n; p += 1) {
    for (let h = 0; h < stride; h += 1) {
      const i = p * stride + h;
      wind[i] = corridor.wind_mph[p][h];
      rain[i] = corridor.rain_in[p][h];
      snow[i] = corridor.snow_in[p][h];
    }
  }
  return { points: corridor.points, stride, wind, rain, snow };
}

export default function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [corridor, setCorridor] = useState<CorridorResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedRoute, setSelectedRoute] = useState(0);
  const [selected, setSelected] = useState<{ routeIndex: number; c: Checkpoint } | null>(null);
  const [variable, setVariable] = useState<WeatherVariable>("wind");
  const [hourIndex, setHourIndex] = useState(0);
  const [showTable, setShowTable] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const heat = useMemo(() => (corridor ? buildHeat(corridor) : null), [corridor]);
  const maxHour = corridor ? Math.min(48, corridor.hours.length - 1) : 48;

  const onSubmit = useCallback(async (req: PlanRequest) => {
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    setLoading(true);
    setError(null);
    setSelected(null);
    try {
      const planResult = await fetchPlan(req, ac.signal);
      setPlan(planResult);
      setSelectedRoute(planResult.recommended_index);
      setHourIndex(0);
      try {
        setCorridor(await fetchCorridor(req, ac.signal));
      } catch {
        setCorridor(null); // routes still render without the heatmap
      }
    } catch (err) {
      if (ac.signal.aborted) return;
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setPlan(null);
      setCorridor(null);
    } finally {
      if (!ac.signal.aborted) setLoading(false);
    }
  }, []);

  const onPick = useCallback((routeIndex: number, c: Checkpoint) => {
    setSelectedRoute(routeIndex);
    setSelected({ routeIndex, c });
  }, []);

  const selectedRouteObj = plan?.routes.find((r) => r.index === selectedRoute) ?? null;

  return (
    <Box sx={{ height: "100vh", display: "flex", flexDirection: "column" }}>
      <AppBar
        position="static"
        color="default"
        sx={{ borderBottom: "1px solid", borderColor: "divider" }}
      >
        <Toolbar variant="dense">
          <Typography variant="h6">Weather-Aware Truck Routing</Typography>
          <Typography variant="caption" color="text.secondary" sx={{ ml: 1.5 }}>
            pre-departure risk and ETA for a loaded truck
          </Typography>
        </Toolbar>
      </AppBar>

      <Box sx={{ flex: 1, display: "flex", minHeight: 0 }}>
        <Paper
          square
          sx={{
            width: 400,
            flex: "0 0 400px",
            overflowY: "auto",
            borderRight: "1px solid",
            borderColor: "divider",
            p: 2,
          }}
        >
          <Stack spacing={2}>
            <PlanForm onSubmit={onSubmit} loading={loading} />
            {error && <Alert severity="error">{error}</Alert>}

            {loading && (
              <Stack direction="row" spacing={1} alignItems="center" color="text.secondary">
                <CircularProgress size={16} />
                <Typography variant="body2">
                  Routing and sampling weather at each checkpoint…
                </Typography>
              </Stack>
            )}

            {plan && !loading && (
              <>
                <Divider />
                <Recommendation plan={plan} />
                <RouteCards
                  routes={plan.routes}
                  selectedIndex={selectedRoute}
                  recommendedIndex={plan.recommended_index}
                  onSelect={setSelectedRoute}
                />
                {(() => {
                  const truck = plan.routes.filter((r) => r.truck_aware);
                  if (truck.length === 0) {
                    return (
                      <Alert severity="info" sx={{ py: 0 }}>
                        Routing via the keyless fallback (OSRM); not weight-aware. Add an ORS key
                        for truck routing.
                      </Alert>
                    );
                  }
                  if (truck.length < plan.routes.length) {
                    const nums = truck.map((r) => `Route ${r.index + 1}`).join(", ");
                    return (
                      <Alert severity="info" sx={{ py: 0 }}>
                        {nums} {truck.length === 1 ? "is" : "are"} truck-aware (OpenRouteService
                        driving-hgv with the load weight applied). The other routes are OSRM
                        alternatives for comparison and are not weight-restricted.
                      </Alert>
                    );
                  }
                  return null;
                })()}
                {plan.route_count < 3 && (
                  <Typography variant="caption" color="text.secondary">
                    The routing provider returned {plan.route_count} alternative
                    {plan.route_count === 1 ? "" : "s"} for this pair, not 3.
                  </Typography>
                )}
                <Divider />
                <Legend />
                <Button
                  size="small"
                  onClick={() => setShowTable((v) => !v)}
                  sx={{ alignSelf: "flex-start" }}
                >
                  {showTable ? "Hide" : "Show"} checkpoint table (route {selectedRoute + 1})
                </Button>
                {showTable && selectedRouteObj && <CheckpointTable route={selectedRouteObj} />}
              </>
            )}
          </Stack>
        </Paper>

        <Box sx={{ flex: 1, position: "relative", minWidth: 0 }}>
          {SHOW_FPS && <FpsMeter />}
          {plan ? (
            <>
              <RouteMap
                routes={plan.routes}
                recommendedIndex={plan.recommended_index}
                selectedRouteIndex={selectedRoute}
                heat={heat}
                variable={variable}
                hourIndex={hourIndex}
                onPickCheckpoint={onPick}
              />
              {corridor && (
                <HeatmapControls
                  variable={variable}
                  onVariable={setVariable}
                  hourIndex={hourIndex}
                  onHour={setHourIndex}
                  hours={corridor.hours}
                  maxHour={maxHour}
                />
              )}
              <CheckpointPanel
                checkpoint={selected?.c ?? null}
                routeNumber={selected ? selected.routeIndex + 1 : null}
                onClose={() => setSelected(null)}
              />
            </>
          ) : (
            <Box
              sx={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "text.secondary",
                px: 4,
                textAlign: "center",
              }}
            >
              <Typography variant="body2">
                Enter an origin, destination, departure time and load to plan a route. The map shows
                three alternatives, weather risk at each checkpoint, and a forecast heatmap along
                the corridor.
              </Typography>
            </Box>
          )}
        </Box>
      </Box>
    </Box>
  );
}
