import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import { clock } from "../format";
import type { Route } from "../types";
import RiskChip from "./RiskChip";

// The map's text alternative (brief section 9): the same numbers, readable and
// screen-reader friendly, for anyone who would rather read than hover.
export default function CheckpointTable({ route }: { route: Route }) {
  return (
    <TableContainer sx={{ maxHeight: 320 }}>
      <Table size="small" stickyHeader aria-label={`Checkpoints for route ${route.index + 1}`}>
        <TableHead>
          <TableRow>
            <TableCell align="right">Mile</TableCell>
            <TableCell>ETA</TableCell>
            <TableCell>Risk</TableCell>
            <TableCell align="right">Wind</TableCell>
            <TableCell align="right">Rain</TableCell>
            <TableCell align="right">Snow</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {route.checkpoints.map((c) => (
            <TableRow key={c.index} sx={{ opacity: c.low_confidence ? 0.6 : 1 }}>
              <TableCell align="right" className="tnum">
                {Math.round(c.mile_marker)}
              </TableCell>
              <TableCell className="tnum">{clock(c.eta)}</TableCell>
              <TableCell>
                <RiskChip level={c.risk} dense />
              </TableCell>
              <TableCell align="right" className="tnum">
                {c.wind_mph.toFixed(1)}
              </TableCell>
              <TableCell align="right" className="tnum">
                {c.rain_in.toFixed(2)}
              </TableCell>
              <TableCell align="right" className="tnum">
                {c.snow_in.toFixed(2)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
