import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api } from "./api";
import { Masthead } from "./components/Masthead";
import { EvaluationView } from "./views/EvaluationView";
import { RegisterView } from "./views/RegisterView";
import { ReviewView } from "./views/ReviewView";
import type { RuntimeConfig } from "./types";

export default function App() {
  const [config, setConfig] = useState<RuntimeConfig | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);

  useEffect(() => {
    api.config().then(setConfig).catch(() => setConfig(null));
  }, []);

  const review = (
    <ReviewView
      config={config}
      refreshToken={refreshToken}
      onChanged={() => setRefreshToken((t) => t + 1)}
    />
  );

  return (
    <div className="flex h-full flex-col">
      <Masthead llmConfigured={Boolean(config?.llm_configured)} />
      <div className="flex min-h-0 flex-1 flex-col">
        <Routes>
          <Route path="/" element={review} />
          <Route path="/applications" element={review} />
          <Route path="/applications/:appId" element={review} />
          <Route path="/register" element={<RegisterView refreshToken={refreshToken} />} />
          <Route
            path="/evaluate"
            element={<EvaluationView llmConfigured={Boolean(config?.llm_configured)} />}
          />
          <Route path="*" element={<Navigate to="/applications" replace />} />
        </Routes>
      </div>
    </div>
  );
}
