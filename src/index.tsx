import {
  ButtonItem,
  definePlugin,
  PanelSection,
  PanelSectionRow,
  ServerAPI,
  staticClasses,
  Field,
} from "decky-frontend-lib";
import { VFC, useEffect, useState } from "react";

type Status = {
  success?: boolean;
  active?: boolean;
  url?: string;
  service?: string;
};

const Content: VFC<{ serverAPI: ServerAPI }> = ({ serverAPI }) => {
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = async () => {
    setBusy(true);
    try {
      const res = await serverAPI.callPluginMethod<{}, Status>("get_status", {});
      const r: any = (res as any)?.result ?? res;
      setStatus(r || { success: false });
    } catch (e) {
      setStatus({ success: false });
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const url = status?.url || "http://localhost/speeddial.html";

  return (
    <PanelSection title="Speed Dial">
      <PanelSectionRow>
        <Field
          label="Service"
          description={status ? (status.active ? "Running" : "Not running") : "Checking..."}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <Field label="URL" description={url} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} onClick={refresh}>
          {busy ? "Refreshing..." : "Refresh status"}
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <Field
          label="How to use"
          description="Open the URL above in the Decky browser. It shows favorites from your browser settings."
        />
      </PanelSectionRow>
    </PanelSection>
  );
};

export default definePlugin((serverApi: ServerAPI) => {
  return {
    title: <div className={staticClasses.Title}>Speed Dial</div>,
    content: <Content serverAPI={serverApi} />,
    icon: (
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" width="1em" height="1em">
        <path d="M12 2a10 10 0 1 0 10 10A10.011 10.011 0 0 0 12 2zm1 14.93V19h-2v-2.07A8.006 8.006 0 0 1 4.07 13H2v-2h2.07A8.006 8.006 0 0 1 11 4.07V2h2v2.07A8.006 8.006 0 0 1 19.93 11H22v2h-2.07A8.006 8.006 0 0 1 13 16.93zM12 8a4 4 0 1 0 4 4 4.005 4.005 0 0 0-4-4z" />
      </svg>
    ),
  };
});
