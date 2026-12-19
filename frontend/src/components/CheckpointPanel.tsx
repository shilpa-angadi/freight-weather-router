import Box from "@mui/material/Box";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import CloseIcon from "@mui/icons-material/Close";
import { clock, dayClock, leadTime, LOCAL_TZ } from "../format";
import type { Checkpoint } from "../types";
import RiskChip from "./RiskChip";

interface Props {
  checkpoint: Checkpoint | null;
  routeNumber: number | null;
  onClose: () => void;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <Stack direction="row" justifyContent="space-between">
      <Typography variant="body2" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="body2" className="tnum">
        {value}
      </Typography>
    </Stack>
  );
}

// A side panel, not a modal (brief section 9).
export default function CheckpointPanel({ checkpoint, routeNumber, onClose }: Props) {
  if (!checkpoint) return null;
  const c = checkpoint;
  return (
    <Box
      sx={{
        position: "absolute",
        top: 12,
        right: 12,
        width: 280,
        bgcolor: "background.paper",
        border: "1px solid",
        borderColor: "divider",
        borderRadius: 1,
        p: 1.5,
        boxShadow: 2,
        zIndex: 5,
      }}
      role="region"
      aria-label="Checkpoint detail"
    >
      <Stack direction="row" justifyContent="space-between" alignItems="center">
        <Typography variant="subtitle2">
          Route {routeNumber} · mile {Math.round(c.mile_marker)}
        </Typography>
        <IconButton size="small" onClick={onClose} aria-label="Close checkpoint detail">
          <CloseIcon fontSize="small" />
        </IconButton>
      </Stack>
      <Box sx={{ my: 1 }}>
        <RiskChip level={c.risk} />
      </Box>
      <Typography variant="caption" color="text.secondary">
        {c.rule}
      </Typography>
      <Divider sx={{ my: 1 }} />
      <Stack spacing={0.5}>
        <Row label={`ETA (${LOCAL_TZ})`} value={dayClock(c.eta)} />
        <Row label="Lead time" value={leadTime(c.lead_hours)} />
        <Row label="Wind" value={`${c.wind_mph.toFixed(1)} mph (gust ${c.gust_mph.toFixed(0)})`} />
        <Row label="Rain" value={`${c.rain_in.toFixed(2)} in/hr`} />
        <Row label="Snow" value={`${c.snow_in.toFixed(2)} in/hr`} />
        <Row label="Temp" value={`${c.temp_f.toFixed(0)} °F`} />
      </Stack>
      {c.low_confidence && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
          More than 24h out at {clock(c.eta)} — indicative, not precise.
        </Typography>
      )}
      {c.advisories.length > 0 && (
        <>
          <Divider sx={{ my: 1 }} />
          {c.advisories.map((note) => (
            <Typography key={note} variant="caption" sx={{ display: "block" }}>
              • {note}
            </Typography>
          ))}
        </>
      )}
    </Box>
  );
}
