import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { hoursMinutes, miles } from "../format";
import type { Route } from "../types";

interface Props {
  routes: Route[];
  selectedIndex: number;
  recommendedIndex: number;
  onSelect: (index: number) => void;
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Box sx={{ textAlign: "right" }}>
      <Typography variant="caption" color="text.secondary" display="block">
        {label}
      </Typography>
      <Typography variant="body2" className="tnum" fontWeight={600}>
        {value}
      </Typography>
    </Box>
  );
}

export default function RouteCards({ routes, selectedIndex, recommendedIndex, onSelect }: Props) {
  // Recommended first, then the rest in rank order as returned.
  const ordered = [...routes].sort((a, b) => {
    if (a.index === recommendedIndex) return -1;
    if (b.index === recommendedIndex) return 1;
    return a.index - b.index;
  });

  return (
    <Stack spacing={1}>
      {ordered.map((route) => {
        const selected = route.index === selectedIndex;
        const recommended = route.index === recommendedIndex;
        return (
          <Card
            key={route.index}
            sx={{
              borderColor: selected ? "primary.main" : undefined,
              borderWidth: selected ? 2 : 1,
              bgcolor: recommended ? "rgba(31,58,95,0.04)" : "background.paper",
            }}
          >
            <CardActionArea onClick={() => onSelect(route.index)} sx={{ p: 1.25 }}>
              <Stack
                direction="row"
                justifyContent="space-between"
                alignItems="center"
                sx={{ mb: 0.5 }}
              >
                <Stack direction="row" spacing={0.75} alignItems="center">
                  <Typography variant="subtitle2">Route {route.index + 1}</Typography>
                  {recommended && <Chip size="small" color="primary" label="Recommended" />}
                  {!route.summary.drivable && (
                    <Chip size="small" color="error" label="Not drivable" />
                  )}
                  <Chip
                    size="small"
                    variant="outlined"
                    color={route.truck_aware ? "success" : "default"}
                    label={route.truck_aware ? "Truck-aware" : "OSRM alt"}
                  />
                </Stack>
                <Typography variant="caption" color="text.secondary" className="tnum">
                  {miles(route.summary.distance_miles)} · {hoursMinutes(route.summary.duration_s)}
                </Typography>
              </Stack>
              <Stack direction="row" spacing={2} justifyContent="flex-end">
                <Metric label="Severe mi" value={route.summary.severe_miles.toFixed(0)} />
                <Metric label="High mi" value={route.summary.high_miles.toFixed(0)} />
                <Metric label="Avg risk" value={route.summary.avg_risk.toFixed(2)} />
                <Metric label="Advisories" value={String(route.summary.advisories)} />
              </Stack>
            </CardActionArea>
          </Card>
        );
      })}
    </Stack>
  );
}
