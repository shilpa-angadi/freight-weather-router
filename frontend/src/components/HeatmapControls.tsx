import Box from "@mui/material/Box";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import Slider from "@mui/material/Slider";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { dayClock, LOCAL_TZ } from "../format";
import type { WeatherVariable } from "../types";

interface Props {
  variable: WeatherVariable;
  onVariable: (v: WeatherVariable) => void;
  hourIndex: number;
  onHour: (h: number) => void;
  hours: string[];
  maxHour: number;
}

const VARIABLES: { value: WeatherVariable; label: string }[] = [
  { value: "wind", label: "Wind" },
  { value: "rain", label: "Rain" },
  { value: "snow", label: "Snow" },
];

// Overlaid at the bottom of the map. The slider carries an hour index only;
// moving it never refetches and never rebuilds layer data (brief section 8).
export default function HeatmapControls({
  variable,
  onVariable,
  hourIndex,
  onHour,
  hours,
  maxHour,
}: Props) {
  const stamp = hours[hourIndex] ? dayClock(hours[hourIndex]) : "";
  return (
    <Box
      sx={{
        position: "absolute",
        left: 12,
        right: 12,
        bottom: 12,
        bgcolor: "rgba(255,255,255,0.95)",
        border: "1px solid",
        borderColor: "divider",
        borderRadius: 1,
        px: 2,
        py: 1,
        zIndex: 5,
      }}
    >
      <Stack direction="row" spacing={2} alignItems="center">
        <Select
          value={variable}
          onChange={(e) => onVariable(e.target.value as WeatherVariable)}
          size="small"
          aria-label="Heatmap variable"
          sx={{ minWidth: 110 }}
        >
          {VARIABLES.map((v) => (
            <MenuItem key={v.value} value={v.value}>
              {v.label}
            </MenuItem>
          ))}
        </Select>
        <Box sx={{ flex: 1, px: 1 }}>
          <Slider
            value={hourIndex}
            min={0}
            max={maxHour}
            step={1}
            marks={[
              { value: 0, label: "now" },
              { value: 24, label: "+24h" },
              { value: Math.min(48, maxHour), label: "+48h" },
            ]}
            onChange={(_, value) => onHour(value as number)}
            aria-label="Forecast hour offset"
            valueLabelDisplay="auto"
            valueLabelFormat={() => `+${hourIndex}h`}
          />
        </Box>
        <Typography variant="body2" className="tnum" sx={{ minWidth: 140, textAlign: "right" }}>
          {stamp} {LOCAL_TZ}
        </Typography>
      </Stack>
    </Box>
  );
}
