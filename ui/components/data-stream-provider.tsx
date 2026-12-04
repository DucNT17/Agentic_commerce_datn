"use client";

import type { DataUIPart } from "ai";
import type React from "react";
import { createContext, useContext, useMemo, useState } from "react";
import type {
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
  const [latestArtifact, setLatestArtifact] =
    useState<ArtifactSummaryPayload | null>(null);
  const [latestProducts, setLatestProducts] =
    useState<CommerceResultsPayload | null>(null);

  const value = useMemo(
    () => ({
      dataStream,
      setDataStream,
      agentStatus,
      setAgentStatus,
      latestArtifact,
      setLatestArtifact,
      latestProducts,
      setLatestProducts,
    }),
    [dataStream, agentStatus, latestArtifact, latestProducts]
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
