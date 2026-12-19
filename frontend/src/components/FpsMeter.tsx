import { useEffect, useRef, useState } from "react";
import Box from "@mui/material/Box";

// A small frame-rate readout, shown only with ?fps in the URL so it appears in
// the Loom and not for ordinary users (brief section 8 and 12).
export default function FpsMeter() {
  const [fps, setFps] = useState(0);
  const frames = useRef(0);
  const last = useRef(performance.now());

  useEffect(() => {
    let raf = 0;
    const tick = () => {
      frames.current += 1;
      const now = performance.now();
      if (now - last.current >= 500) {
        setFps(Math.round((frames.current * 1000) / (now - last.current)));
        frames.current = 0;
        last.current = now;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  return (
    <Box
      sx={{
        position: "absolute",
        top: 12,
        left: 12,
        px: 1,
        py: 0.5,
        bgcolor: "rgba(26,31,41,0.85)",
        color: "#fff",
        borderRadius: 1,
        fontVariantNumeric: "tabular-nums",
        fontSize: 12,
        zIndex: 6,
      }}
    >
      {fps} fps
    </Box>
  );
}
