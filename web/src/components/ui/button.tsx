import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center rounded-none border border-transparent bg-clip-padding text-[12px] font-normal tracking-tight whitespace-nowrap transition-colors outline-none select-none focus-visible:border-[var(--blue)] focus-visible:ring-1 focus-visible:ring-[var(--blue)] active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-3.5",
  {
    variants: {
      variant: {
        default: "border-[var(--blue)] bg-[var(--blue)] text-[var(--blue-ink)] hover:bg-[var(--terminal-accent-hover)]",
        outline:
          "border-[var(--line)] bg-[var(--bg)] text-[var(--ink)] hover:border-[var(--ink)]",
        secondary:
          "border-[var(--ink)] bg-[var(--bg)] text-[var(--ink)] hover:bg-[var(--canvas)]",
        ghost: "hover:bg-[var(--canvas)] text-[var(--ink)]",
        destructive:
          "border-[var(--blue)] bg-[var(--bg)] text-[var(--blue)] hover:bg-[var(--terminal-accent-soft)]",
        link: "text-[var(--blue)] underline-offset-4 hover:underline",
      },
      size: {
        default: "h-7 gap-1.5 px-3",
        xs: "h-6 gap-1 px-2 text-[10px]",
        sm: "h-7 gap-1 px-2.5 text-[11px]",
        lg: "h-9 gap-2 px-4",
        icon: "size-7",
        "icon-xs": "size-6",
        "icon-sm": "size-7",
        "icon-lg": "size-9",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
