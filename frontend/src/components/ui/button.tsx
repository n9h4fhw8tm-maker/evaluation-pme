import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

const variantes = cva(
  "inline-flex items-center justify-center gap-2 rounded-md text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primaire disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primaire: "bg-primaire text-white hover:bg-primaire/90",
        secondaire: "border border-bordure bg-surface text-texte hover:bg-primaire-clair",
        fantome: "text-attenue hover:bg-primaire-clair hover:text-texte",
      },
      taille: { normal: "h-9 px-4", petit: "h-8 px-3 text-xs" },
    },
    defaultVariants: { variant: "primaire", taille: "normal" },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof variantes> {
  asChild?: boolean;
}

export function Button({ className, variant, taille, asChild = false, ...props }: ButtonProps) {
  const Composant = asChild ? Slot : "button";
  return <Composant className={cn(variantes({ variant, taille }), className)} {...props} />;
}
