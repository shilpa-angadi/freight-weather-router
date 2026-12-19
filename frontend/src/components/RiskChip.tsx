import Box from "@mui/material/Box";
import type { RiskLevel } from "../risk";
import { RISK_HEX } from "../risk";

// Swatch plus the word, always together: risk is never colour alone.
export default function RiskChip({ level, dense = false }: { level: RiskLevel; dense?: boolean }) {
  return (
    <Box
      component="span"
      sx={{ display: "inline-flex", alignItems: "center", gap: 0.75, whiteSpace: "nowrap" }}
    >
      <Box
        aria-hidden
        sx={{
          width: dense ? 10 : 12,
          height: dense ? 10 : 12,
          borderRadius: "2px",
          bgcolor: RISK_HEX[level],
          flex: "0 0 auto",
          border: "1px solid rgba(0,0,0,0.25)",
        }}
      />
      <Box component="span" sx={{ fontSize: dense ? 12 : 13 }}>
        {level}
      </Box>
    </Box>
  );
}
