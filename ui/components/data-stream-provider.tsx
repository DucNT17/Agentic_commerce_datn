"use client";

import type { DataUIPart } from "ai";
import type React from "react";
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type {
  AgentActivityStep,
  AgentStatusPayload,
  ArtifactSummaryPayload,
  CommerceResultsPayload,
  CustomUIDataTypes,
} from "@/lib/types";

type DataStreamContextValue = {
  dataStream: DataUIPart<CustomUIDataTypes>[];
  setDataStream: React.Dispatch<
    React.SetStateAction<DataUIPart<CustomUIDataTypes>[]>
  >;
  agentStatus: AgentStatusPayload | null;
  setAgentStatus: React.Dispatch<
    React.SetStateAction<AgentStatusPayload | null>
  >;
  activitySteps: AgentActivityStep[];
  setActivitySteps: React.Dispatch<React.SetStateAction<AgentActivityStep[]>>;
  upsertActivityStep: (step: AgentActivityStep) => void;
  latestArtifact: ArtifactSummaryPayload | null;
  setLatestArtifact: React.Dispatch<
    React.SetStateAction<ArtifactSummaryPayload | null>
  >;
  latestProducts: CommerceResultsPayload | null;
  setLatestProducts: React.Dispatch<
    React.SetStateAction<CommerceResultsPayload | null>
  >;
};

const DataStreamContext = createContext<DataStreamContextValue | null>(null);

export function DataStreamProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [dataStream, setDataStream] = useState<DataUIPart<CustomUIDataTypes>[]>(
    []
  );
  const [agentStatus, setAgentStatus] = useState<AgentStatusPayload | null>(
    null
  );
  const [activitySteps, setActivitySteps] = useState<AgentActivityStep[]>([]);
  const [latestArtifact, setLatestArtifact] =
    useState<ArtifactSummaryPayload | null>(null);
  const [latestProducts, setLatestProducts] =
    useState<CommerceResultsPayload | null>(null);

  const upsertActivityStep = useCallback((step: AgentActivityStep) => {
    setActivitySteps((prev) => {
      const idx = prev.findIndex((item) => item.id === step.id);
      if (idx === -1) {
        return [...prev, step];
      }
      const next = [...prev];
      next[idx] = {
        ...next[idx],
        ...step,
        detail: step.detail ?? next[idx].detail,
        tool: step.tool ?? next[idx].tool,
      };
      return next;
    });
  }, []);

  const value = useMemo(
    () => ({
      dataStream,
      setDataStream,
      agentStatus,
      setAgentStatus,
      activitySteps,
      setActivitySteps,
      upsertActivityStep,
      latestArtifact,
      setLatestArtifact,
      latestProducts,
      setLatestProducts,
    }),
    [
      dataStream,
      agentStatus,
      activitySteps,
      upsertActivityStep,
      latestArtifact,
      latestProducts,
    ]
  );

  return (
    <DataStreamContext.Provider value={value}>
      {children}
    </DataStreamContext.Provider>
  );
}

export function useDataStream() {
  const context = useContext(DataStreamContext);
  if (!context) {
    throw new Error("useDataStream must be used within a DataStreamProvider");
  }
  return context;
}
