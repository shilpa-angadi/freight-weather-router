import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { PlanResponse } from "../types";

// The loudest thing on the screen (brief section 9). If the best route still
// contains a No-Travel checkpoint, that becomes the headline, not a red dot.
export default function Recommendation({ plan }: { plan: PlanResponse }) {
  return (
    <Box>
      {plan.no_travel_headline && (
        <Alert severity="error" sx={{ mb: 1 }}>
          {plan.no_travel_headline}
        </Alert>
      )}
      <Typography variant="subtitle2" color="text.secondary" gutterBottom>
        Recommended: Route {plan.recommended_index + 1}
      </Typography>
      <Typography variant="body2" sx={{ mb: 0.5 }}>
        {plan.reason}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        {plan.departure_line}
      </Typography>
    </Box>
  );
}
