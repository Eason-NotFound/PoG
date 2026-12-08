"use client";

import { useEffect, useState } from "react";
import {
  formatAtomic,
  isChainConfirmed,
  isPendingOperation,
  type A2Operation,
} from "@/lib/a2-workbench";
import {
  portalA2Action,
  portalA2Read,
  type PortalA2State,
} from "@/lib/portal-a2";
import { useI18n } from "./language-provider";

const actions = ["request", "approve", "execute", "claim"] as const;
type RefundAction = (typeof actions)[number];

export default function ProjectRefunds({
  integration,
}: {
  integration: PortalA2State;
}) {
  const { locale } = useI18n();
  const label = (en: string, zh: string) => (locale === "en" ? en : zh);
  const projects = integration.rawProjects.filter(
    (project) => project.chainState.verified,
  );
  const scope = [
    integration.context.binding.namespaceId,
    integration.context.binding.instanceId,
    integration.currentUser.id,
    integration.currentUser.role,
  ].join(":");
  const [selected, setSelected] = useState("");
  const projectId = projects.some((project) => project.id === selected)
    ? selected
    : "";
  const [snapshot, setSnapshot] = useState<Record<string, unknown> | null>(
    null,
  );
  const [error, setError] = useState("");
  const [pending, setPending] = useState<A2Operation | null>(null);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    setSelected("");
    setPending(null);
    setSnapshot(null);
    setError("");
  }, [scope]);

  useEffect(() => {
    if (!projectId) return;
    let live = true;
    portalA2Read("refund.read", { projectId })
      .then((result) => {
        if (result.projectId !== projectId || result.demoOnly !== true)
          throw new Error(
            "Local refund response does not match the selected project.",
          );
        if (live) setSnapshot(result);
      })
      .catch((cause: unknown) => {
        if (live)
          setError(cause instanceof Error ? cause.message : String(cause));
      });
    return () => {
      live = false;
    };
  }, [projectId, revision, scope]);

  useEffect(() => {
    const operationId = pending?.operationId;
    if (!operationId || !isPendingOperation(pending)) return;
    let live = true;
    const timer = window.setInterval(() => {
      portalA2Read("operation.read", { operationId })
        .then((value) => {
          if (!live || value.operationId !== operationId) return;
          setPending(value as A2Operation);
          if (!isPendingOperation(value as A2Operation))
            setRevision((value) => value + 1);
        })
        .catch((cause: unknown) => {
          if (live)
            setError(cause instanceof Error ? cause.message : String(cause));
        });
    }, 1800);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [pending]);

  const descriptions = {
    request: label("Request project closing", "申請結束專案"),
    approve: label("Approve these close terms", "批准此結算條件"),
    execute: label("Finalize close and unlock refunds", "完成結算並開放退款"),
    claim: label("Claim my MockHKD refund", "領取我的 MockHKD 退款"),
  };

  async function run(action: RefundAction) {
    if (!snapshot || !projectId) return;
    if (!window.confirm(descriptions[action] + "?")) return;
    setBusy(true);
    setError("");
    try {
      const body: Record<string, unknown> = { projectId, confirm: true };
      if (action === "approve")
        body.expectedTermsHash = snapshot.closeTermsHash;
      const result = await portalA2Action("refund." + action, body, undefined, {
        expectedState: integration,
      });
      if (!result.operation?.operationId)
        throw new Error("Missing refund operation.");
      setPending(result.operation);
      setRevision((value) => value + 1);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  }

  if (!projects.length) return null;
  const refund = snapshot?.refundPoolAtomic;
  const donor = snapshot?.donorRefundAtomic;
  const reasons: Record<string, string> = {
    refund_procurements_open: label(
      "Resolve open procurements and reservations first.",
      "請先處理未結採購與預留款項。",
    ),
    refund_project_operations_pending: label(
      "Wait for pending project operations to finish.",
      "請等待專案操作處理完成。",
    ),
    refund_funding_unreconciled: label(
      "Complete pending funding and allocate unused project credits before closing.",
      "請先核對待處理注資並使用尚未捐入的專案資金。",
    ),
  };

  const states: Record<string, string> = {
    active: label("Active", "進行中"),
    closing: label("Closing", "結算中"),
    refundable: label("Refundable", "可退款"),
    closed: label("Closed", "已結束"),
  };

  return (
    <section className="panel">
      <div className="panel-title">
        <h2>{label("Project closing and refunds", "專案結算與退款")}</h2>
      </div>
      <p>
        {label(
          "Refunds use MockHKD test tokens and return to original donor wallets after reconciliation.",
          "完成核帳後，MockHKD 測試幣退回原捐款錢包。",
        )}
      </p>
      <label>
        {label("Project", "專案")}
        <select
          value={projectId}
          disabled={busy}
          onChange={(event) => {
            setSelected(event.target.value);
            setSnapshot(null);
            setPending(null);
            setError("");
          }}
        >
          <option value="">
            {label("Select a confirmed project", "選擇已確認專案")}
          </option>
          {projects.map((project) => (
            <option key={project.id} value={project.id}>
              {project.title}
            </option>
          ))}
        </select>
      </label>
      {snapshot && (
        <>
          <p className="notice">
            {states[String(snapshot.state)]} ·{" "}
            {snapshot.refundSnapshotted
              ? label("Refund pool:", "退款池：")
              : label(
                  "Balance before final reconciliation:",
                  "正式核帳前餘額：",
                )}{" "}
            {typeof refund === "string" ? formatAtomic(refund) : "—"} MockHKD
          </p>
          <p>
            {label("Unresolved procurements:", "未結清採購：")}{" "}
            {String(snapshot.unresolvedProcurements)}
          </p>
          {typeof snapshot.requestBlockReason === "string" && (
            <p className="notice">
              {reasons[snapshot.requestBlockReason] ??
                label("Closing is currently blocked.", "目前無法結算。")}
            </p>
          )}
          {typeof donor === "string" && snapshot.refundSnapshotted === true && (
            <p>
              {snapshot.donorClaimed
                ? label("My claimed refund:", "我已領取：")
                : label("My refund:", "我的退款：")}{" "}
              {formatAtomic(donor)} MockHKD
            </p>
          )}
          {typeof snapshot.closeTermsHash === "string" && (
            <code className="hash-value">{snapshot.closeTermsHash}</code>
          )}
          <div className="button-row">
            {actions.map((action) => {
              const key = "can" + action[0].toUpperCase() + action.slice(1);
              return (
                snapshot[key] === true && (
                  <button
                    key={action}
                    className="primary"
                    disabled={
                      busy || !!(pending && isPendingOperation(pending))
                    }
                    onClick={() => void run(action)}
                  >
                    {descriptions[action]}
                  </button>
                )
              );
            })}
            <button onClick={() => setRevision((value) => value + 1)}>
              {label("Refresh", "重新整理")}
            </button>
          </div>
        </>
      )}
      {pending && (
        <p role="status">
          {label("Operation:", "操作：")}{" "}
          {isChainConfirmed(pending)
            ? label("Confirmed on the local chain", "本地鏈已確認")
            : pending.status}
          {pending.errorMessage && " · " + pending.errorMessage}
        </p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  );
}
