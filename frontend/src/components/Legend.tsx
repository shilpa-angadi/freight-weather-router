import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { RISK_ORDER } from "../risk";
import RiskChip from "./RiskChip";

// Explains the risk ramp and the reduced-opacity convention for checkpoints more
// than 24 hours out (brief section 6, forecast confidence).
export default function Legend() {
  return (
    <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1.5 }}>
      {RISK_ORDER.map((level) => (
        <RiskChip key={level} level={level} dense />
      ))}
      <Box sx={{ display: "inline-flex", alignItems: "center", gap: 0.75 }}>
        <Box
          aria-hidden
          sx={{
            width: 10,
            height: 10,
            borderRadius: "2px",
            border: "1px dashed #55607a",
            opacity: 0.5,
          }}
        />
        <Typography variant="caption" color="text.secondary">
          {">"}24h out (indicative)
        </Typography>
      </Box>
    </Box>
  );
}
