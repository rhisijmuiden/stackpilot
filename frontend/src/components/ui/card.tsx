import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-[var(--d-radius)] border border-line bg-raised shadow-card", className)} {...p} />;
}

export function CardHeader({
  title,
  description,
  action,
  icon,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex items-start justify-between gap-3 border-b border-line px-[var(--d-card-x)] py-[var(--d-head-y)]", className)}>
      <div className="flex min-w-0 items-start gap-2.5 comfy:gap-3">
        {icon && <div className="grid size-7 shrink-0 place-items-center rounded-md bg-sunken text-ink [&_svg]:size-4 comfy:mt-0.5 comfy:size-9 comfy:[&_svg]:size-[18px]">{icon}</div>}
        <div className="min-w-0">
          <h2 className="text-[14px] font-bold leading-[22px] comfy:text-[15px] comfy:leading-6">{title}</h2>
          {description && <p className="text-[13px] leading-[18px] text-muted comfy:text-sm comfy:leading-5">{description}</p>}
        </div>
      </div>
      {action && <div className="flex shrink-0 items-center gap-2">{action}</div>}
    </div>
  );
}

export function CardBody({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-[var(--d-card-x)] py-[var(--d-card-y)]", className)} {...p} />;
}
