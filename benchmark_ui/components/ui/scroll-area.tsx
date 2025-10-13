import * as ScrollAreaPrimitive from "@radix-ui/react-scroll-area";
import * as React from "react";

import { cn } from "@/lib/utils";

interface ScrollAreaProps
  extends React.ComponentPropsWithoutRef<typeof ScrollAreaPrimitive.Root> {
  viewportRef?: React.RefObject<HTMLDivElement> | React.Ref<HTMLDivElement>;
  edgeGradient?: boolean;
  edgeGradientColor?: string;
  orientation?: "vertical" | "horizontal" | "both";
}

const ScrollArea = React.forwardRef<
  React.ElementRef<typeof ScrollAreaPrimitive.Root>,
  ScrollAreaProps
>(
  (
    {
      className,
      children,
      viewportRef,
      edgeGradient = true,
      edgeGradientColor = "white",
      orientation = "vertical",
      ...props
    },
    ref,
  ) => {
    const [canScrollTop, setCanScrollTop] = React.useState(false);
    const [canScrollBottom, setCanScrollBottom] = React.useState(false);
    const [canScrollLeft, setCanScrollLeft] = React.useState(false);
    const [canScrollRight, setCanScrollRight] = React.useState(false);

    const internalViewportRef = React.useRef<HTMLDivElement>(null);
    const combinedRef = React.useCallback(
      (node: HTMLDivElement) => {
        // Set the internal ref
        internalViewportRef.current = node;

        // Handle external refs
        if (viewportRef) {
          if (typeof viewportRef === "function") {
            viewportRef(node);
          } else {
            viewportRef.current = node;
          }
        }
      },
      [viewportRef],
    );

    React.useEffect(() => {
      const viewport = internalViewportRef.current;
      if (!viewport || !edgeGradient) return;

      const checkScroll = () => {
        const {
          scrollTop,
          scrollHeight,
          clientHeight,
          scrollLeft,
          scrollWidth,
          clientWidth,
        } = viewport;

        // Vertical scroll detection
        if (orientation === "vertical" || orientation === "both") {
          setCanScrollTop(scrollTop > 0);
          setCanScrollBottom(scrollTop + clientHeight < scrollHeight - 1);
        }

        // Horizontal scroll detection
        if (orientation === "horizontal" || orientation === "both") {
          setCanScrollLeft(scrollLeft > 0);
          setCanScrollRight(scrollLeft + clientWidth < scrollWidth - 1);
        }
      };

      // Initial check
      checkScroll();

      // Add scroll listener
      viewport.addEventListener("scroll", checkScroll);

      // Also listen for content changes using ResizeObserver
      const resizeObserver = new ResizeObserver(checkScroll);
      resizeObserver.observe(viewport);

      // Observe all children for size changes
      const childObserver = new MutationObserver(checkScroll);
      childObserver.observe(viewport, {
        childList: true,
        subtree: true,
        attributes: true,
      });

      return () => {
        viewport.removeEventListener("scroll", checkScroll);
        resizeObserver.disconnect();
        childObserver.disconnect();
      };
    }, [edgeGradient, orientation]);

    // Create gradient styles
    const gradientSize = "10px";
    const createGradient = (direction: string) => {
      const isHex = edgeGradientColor.startsWith("#");
      const isRgb = edgeGradientColor.startsWith("rgb");
      const colorValue =
        isHex || isRgb
          ? edgeGradientColor
          : `var(--${edgeGradientColor}, ${edgeGradientColor})`;

      switch (direction) {
        case "top":
          return `linear-gradient(to bottom, ${colorValue} 0%, transparent 100%)`;
        case "bottom":
          return `linear-gradient(to top, ${colorValue} 0%, transparent 100%)`;
        case "left":
          return `linear-gradient(to right, ${colorValue} 0%, transparent 100%)`;
        case "right":
          return `linear-gradient(to left, ${colorValue} 0%, transparent 100%)`;
        default:
          return "";
      }
    };

    return (
      <ScrollAreaPrimitive.Root
        ref={ref}
        className={cn("relative overflow-hidden", className)}
        {...props}
      >
        <ScrollAreaPrimitive.Viewport
          ref={combinedRef}
          className="h-full w-full min-w-0 rounded-[inherit] [&>div]:!block"
        >
          {children}
        </ScrollAreaPrimitive.Viewport>

        {/* Edge gradient overlays */}
        {edgeGradient && (
          <>
            {/* Top gradient */}
            {(orientation === "vertical" || orientation === "both") && (
              <div
                className={cn(
                  "pointer-events-none absolute top-0 right-0 left-0 z-10 transition-opacity duration-200",
                  canScrollTop ? "opacity-100" : "opacity-0",
                )}
                style={{
                  height: gradientSize,
                  background: createGradient("top"),
                }}
                aria-hidden="true"
              />
            )}

            {/* Bottom gradient */}
            {(orientation === "vertical" || orientation === "both") && (
              <div
                className={cn(
                  "pointer-events-none absolute right-0 bottom-0 left-0 z-10 transition-opacity duration-200",
                  canScrollBottom ? "opacity-100" : "opacity-0",
                )}
                style={{
                  height: gradientSize,
                  background: createGradient("bottom"),
                }}
                aria-hidden="true"
              />
            )}

            {/* Left gradient */}
            {(orientation === "horizontal" || orientation === "both") && (
              <div
                className={cn(
                  "pointer-events-none absolute top-0 bottom-0 left-0 z-10 transition-opacity duration-200",
                  canScrollLeft ? "opacity-100" : "opacity-0",
                )}
                style={{
                  width: gradientSize,
                  background: createGradient("left"),
                }}
                aria-hidden="true"
              />
            )}

            {/* Right gradient */}
            {(orientation === "horizontal" || orientation === "both") && (
              <div
                className={cn(
                  "pointer-events-none absolute top-0 right-0 bottom-0 z-10 transition-opacity duration-200",
                  canScrollRight ? "opacity-100" : "opacity-0",
                )}
                style={{
                  width: gradientSize,
                  background: createGradient("right"),
                }}
                aria-hidden="true"
              />
            )}
          </>
        )}

        <ScrollBar />
        <ScrollAreaPrimitive.Corner />
      </ScrollAreaPrimitive.Root>
    );
  },
);
ScrollArea.displayName = ScrollAreaPrimitive.Root.displayName;

const ScrollBar = React.forwardRef<
  React.ElementRef<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>,
  React.ComponentPropsWithoutRef<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>
>(({ className, orientation = "vertical", ...props }, ref) => (
  <ScrollAreaPrimitive.ScrollAreaScrollbar
    ref={ref}
    orientation={orientation}
    className={cn(
      "flex touch-none transition-colors select-none",
      orientation === "vertical" &&
        "h-full w-2.5 border-l border-l-transparent p-[1px]",
      orientation === "horizontal" &&
        "h-2.5 flex-col border-t border-t-transparent p-[1px]",
      className,
    )}
    {...props}
  >
    <ScrollAreaPrimitive.ScrollAreaThumb className="bg-excelgreydark relative flex-1 rounded-full" />
  </ScrollAreaPrimitive.ScrollAreaScrollbar>
));
ScrollBar.displayName = ScrollAreaPrimitive.ScrollAreaScrollbar.displayName;

export { ScrollArea, ScrollBar };
