import { useState } from "react";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import type { FreightType, IntervalMiles, PlanRequest } from "../types";

interface Props {
  onSubmit: (req: PlanRequest) => void;
  loading: boolean;
}

const FREIGHT: { value: FreightType; label: string }[] = [
  { value: "dry_van", label: "Dry van" },
  { value: "reefer", label: "Reefer" },
  { value: "flatbed", label: "Flatbed" },
];
const INTERVALS: IntervalMiles[] = [10, 25, 50];

function defaultDeparture(): string {
  // Next whole hour, formatted for datetime-local (the input works in local time).
  const d = new Date();
  d.setMinutes(0, 0, 0);
  d.setHours(d.getHours() + 2);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export default function PlanForm({ onSubmit, loading }: Props) {
  const [origin, setOrigin] = useState("Denver, CO");
  const [destination, setDestination] = useState("Chicago, IL");
  const [departure, setDeparture] = useState(defaultDeparture);
  const [loadLb, setLoadLb] = useState("42000");
  const [freight, setFreight] = useState<FreightType>("dry_van");
  const [interval, setInterval] = useState<IntervalMiles>(25);
  const [applyHos, setApplyHos] = useState(true);

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      // datetime-local is local; send an ISO instant so the server reads UTC.
      departure_time: new Date(departure).toISOString(),
      load_lb: Number(loadLb) || 0,
      interval_miles: interval,
      freight_type: freight,
      apply_hos: applyHos,
    });
  }

  return (
    <Box component="form" onSubmit={handleSubmit} noValidate>
      <Stack spacing={1.5}>
        <TextField
          label="Origin"
          value={origin}
          onChange={(e) => setOrigin(e.target.value)}
          size="small"
          required
          fullWidth
        />
        <TextField
          label="Destination"
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          size="small"
          required
          fullWidth
        />
        <TextField
          label="Departure"
          type="datetime-local"
          value={departure}
          onChange={(e) => setDeparture(e.target.value)}
          size="small"
          required
          fullWidth
          InputLabelProps={{ shrink: true }}
        />
        <Stack direction="row" spacing={1.5}>
          <TextField
            label="Load (lb)"
            type="number"
            value={loadLb}
            onChange={(e) => setLoadLb(e.target.value)}
            size="small"
            inputProps={{ min: 0, step: 1000, "aria-label": "Load weight in pounds" }}
            fullWidth
          />
          <TextField
            label="Freight"
            select
            value={freight}
            onChange={(e) => setFreight(e.target.value as FreightType)}
            size="small"
            fullWidth
          >
            {FREIGHT.map((f) => (
              <MenuItem key={f.value} value={f.value}>
                {f.label}
              </MenuItem>
            ))}
          </TextField>
        </Stack>
        <Stack direction="row" spacing={1.5} alignItems="center">
          <TextField
            label="Checkpoint interval"
            select
            value={interval}
            onChange={(e) => setInterval(Number(e.target.value) as IntervalMiles)}
            size="small"
            sx={{ width: 180 }}
          >
            {INTERVALS.map((n) => (
              <MenuItem key={n} value={n}>
                every {n} mi
              </MenuItem>
            ))}
          </TextField>
          <FormControlLabel
            control={<Switch checked={applyHos} onChange={(e) => setApplyHos(e.target.checked)} />}
            label="Apply HOS rest breaks"
          />
        </Stack>
        <Button type="submit" variant="contained" disabled={loading} fullWidth>
          {loading ? "Planning…" : "Plan route"}
        </Button>
      </Stack>
    </Box>
  );
}
