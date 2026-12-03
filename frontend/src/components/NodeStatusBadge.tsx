import {
  AlertCircle,
  CheckCircle,
  Circle,
  Clock,
  Loader,
  MinusCircle,
  SkipForward,
} from "lucide-react";

const STATUS_CONFIG: Record<
  string,
  { icon: typeof Circle; color: string; bg: string; spin?: boolean }
> = {
  pending: { icon: Circle, color: "text-slate-600", bg: "bg-slate-100" },
  running: {
    icon: Loader,
    color: "text-blue-700",
    bg: "bg-blue-100",
    spin: true,
  },
  awaiting_external: {
    icon: Clock,
    color: "text-violet-700",
    bg: "bg-violet-100",
  },
  success: {
    icon: CheckCircle,
    color: "text-emerald-700",
    bg: "bg-emerald-100",
  },
  failed: { icon: AlertCircle, color: "text-red-700", bg: "bg-red-100" },
  cancelled: {
    icon: MinusCircle,
    color: "text-amber-700",
    bg: "bg-amber-100",
  },
  skipped: { icon: SkipForward, color: "text-slate-500", bg: "bg-slate-50" },
};

export default function NodeStatusBadge({
  status,
  size = "sm",
}: {
  status: string;
  size?: "sm" | "lg";
}) {
  const config = STATUS_CONFIG[status] || STATUS_CONFIG.pending;
  const Icon = config.icon;
  const iconSize = size === "lg" ? "w-5 h-5" : "w-3.5 h-3.5";
  const textSize = size === "lg" ? "text-sm" : "text-xs";
  const padding = size === "lg" ? "px-2.5 py-1" : "px-1.5 py-0.5";

  return (
    <span
      className={`inline-flex items-center gap-1 ${padding} rounded-full ${config.bg} ${config.color} ${textSize} font-medium`}
    >
      <Icon className={`${iconSize} ${config.spin ? "animate-spin" : ""}`} />
      {status}
    </span>
  );
}
