import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const variantes = cva("inline-flex items-center rounded px-2 py-0.5 text-xs font-medium", {
  variants: {
    ton: {
      neutre: "bg-primaire-clair text-primaire",
      succes: "bg-succes/10 text-succes",
      attention: "bg-attention/10 text-attention",
      critique: "bg-critique/10 text-critique",
    },
  },
  defaultVariants: { ton: "neutre" },
});

export function Badge({
  className,
  ton,
  ...props
}: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof variantes>) {
  return <span className={cn(variantes({ ton }), className)} {...props} />;
}
