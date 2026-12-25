import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Outlet, useLocation } from "react-router-dom";
import { colors, spacing } from "../../tokens";
import { fadeUp } from "../../animations";

export default function Layout() {
  const location = useLocation();
  const reduceMotion = useReducedMotion();

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        backgroundColor: "var(--color-bg)",
        color: colors.text,
      }}
    >
      

      <main
        style={{
          width: "100%",
          maxWidth: "72rem",
          marginInline: "auto",
          padding: `${spacing.xl} ${spacing.xl}`,
          flex: 1,
        }}
      >
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={reduceMotion ? false : fadeUp.initial}
            animate={fadeUp.animate}
            exit={reduceMotion ? undefined : fadeUp.exit}
            transition={reduceMotion ? { duration: 0 } : fadeUp.transition}
          >
            <Outlet />
          </motion.div>
        </AnimatePresence>
      </main>

      
    </div>
  );
}
