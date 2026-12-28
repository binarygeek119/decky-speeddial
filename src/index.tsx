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

const SPEEDDIAL_URL = "http://127.0.0.1:8888/speeddial/";
const CHROMIUM_TAB = { id: "speeddial", title: "SpeedDial", url: SPEEDDIAL_URL };


type Status = {
  success?: boolean;
  active?: boolean;
  url?: string;
  service?: string;
  version?: string;
  error?: string;
};

type UpdateInfo = {
  success?: boolean;
  current?: string;
  latest?: string;
  update_available?: boolean;
  asset_url?: string;
  error?: string;
  message?: string;
  updated?: boolean;
};

const Content: VFC<{ serverAPI: ServerAPI }> = ({ serverAPI }) => {
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [updating, setUpdating] = useState(false);

  const refresh = async () => {
    setBusy(true);
    setMsg("");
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

  const sync = async () => {
    setBusy(true);
    setMsg("Syncing...");
    try {
      const res = await serverAPI.callPluginMethod<{}, any>("sync_site", {});
      const r: any = (res as any)?.result ?? res;
      setMsg(r?.success ? "Synced to web server." : (r?.error || "Sync failed"));
    } catch (e: any) {
      setMsg(e?.message || "Sync failed");
    } finally {
      setBusy(false);
    }
  };

  const checkUpdate = async () => {
    setCheckingUpdate(true);
    try {
      const res = await serverAPI.callPluginMethod<{}, UpdateInfo>("check_update", {});
      const r: any = (res as any)?.result ?? res;
      setUpdateInfo(r || { success: false, error: "No response" });
    } catch (e: any) {
      setUpdateInfo({ success: false, error: e?.message || "Update check failed" });
    } finally {
      setCheckingUpdate(false);
    }
  };

  const doUpdate = async () => {
    setUpdating(true);
    try {
      const res = await serverAPI.callPluginMethod<{}, UpdateInfo>("do_update", {});
      const r: any = (res as any)?.result ?? res;
      setUpdateInfo(r || { success: false, error: "No response" });
      if (r?.updated) {
        setMsg(r?.restarted ? "Updated. Restarting plugin loader..." : "Updated. Restart plugin loader to apply.");
      } else if (r?.message) {
        setMsg(r.message);
      } else if (r?.error) {
        setMsg(r.error);
      }
    } catch (e: any) {
      setMsg(e?.message || "Update failed");
    } finally {
      setUpdating(false);
    }
  };

  useEffect(() => {
    refresh();
    checkUpdate();
  }, []);

  useEffect(() => {
    let unregister: any = null;
    const doReg = () => {
      const w = window as any;
      const api = w?.DeckyChromiumBrowser || w?.DeckyChromium?.browser;
      if (api?.registerTab) {
        try { unregister = api.registerTab(CHROMIUM_TAB); } catch (e) { console.error("speeddial: failed to register tab", e); }
        return true;
      }
      return false;
    };
    if (!doReg()) {
      const onReady = () => doReg();
      window.addEventListener("decky-chromium-browser-ready", onReady);
      return () => { window.removeEventListener("decky-chromium-browser-ready", onReady); try { unregister?.(); } catch {} };
    }
    return () => { try { unregister?.(); } catch {} };
  }, []);

  const url = status?.url || "http://127.0.0.1:8888/speeddial/";

  return (
    <PanelSection title="Speed Dial">
      <PanelSectionRow>
        <Field
          label="Web server"
          description={status ? (status.active ? "decky-web-server is running" : `decky-web-server not detected${(status as any).error ? ` (${(status as any).error})` : ""}`) : "Checking..."}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <Field label="URL" description={url} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} onClick={refresh}>
          {busy ? "Working..." : "Refresh status"}
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} onClick={sync}>
          {busy ? "Working..." : "Sync to web server"}
        </ButtonItem>
      </PanelSectionRow>
      {msg ? (
        <PanelSectionRow>
          <Field label="Status" description={msg} />
        </PanelSectionRow>
      ) : null}
      <PanelSectionRow>
        <Field label="Version" description={status?.version || updateInfo?.current || "Unknown"} />
      </PanelSectionRow>
      <PanelSectionRow>
        <Field
          label="Latest version"
          description={checkingUpdate ? "Checking..." : (updateInfo?.latest || updateInfo?.error || "Not checked")}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={checkingUpdate || updating} onClick={checkUpdate}>
          {checkingUpdate ? "Checking..." : "Check for update"}
        </ButtonItem>
      </PanelSectionRow>
      {updateInfo?.update_available ? (
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={updating} onClick={doUpdate}>
            {updating ? "Updating..." : `Install update ${updateInfo.latest}`}
          </ButtonItem>
        </PanelSectionRow>
      ) : null}
      <PanelSectionRow>
        <Field
          label="How to use"
          description="Requires the decky-web-server plugin. This plugin syncs the Speed Dial site into it and serves it at the URL above."
        />
      </PanelSectionRow>
    </PanelSection>
  );
};

export default definePlugin((serverApi: ServerAPI) => {
  let unregister: any = null;
  const doReg = () => {
    const w = window as any;
    const api = w?.DeckyChromiumBrowser || w?.DeckyChromium?.browser;
    if (api?.registerTab) {
      try { unregister = api.registerTab(CHROMIUM_TAB); } catch (e) { console.error("speeddial: failed to register tab", e); }
      return true;
    }
    return false;
  };
  const onReady = () => doReg();
  if (!doReg()) {
    window.addEventListener("decky-chromium-browser-ready", onReady);
  }

  return {
    title: <div className={staticClasses.Title}>Speed Dial</div>,
    content: <Content serverAPI={serverApi} />,
    icon: (
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" width="1em" height="1em">
        <path d="M12 2a10 10 0 1 0 10 10A10.011 10.011 0 0 0 12 2zm1 14.93V19h-2v-2.07A8.006 8.006 0 0 1 4.07 13H2v-2h2.07A8.006 8.006 0 0 1 11 4.07V2h2v2.07A8.006 8.006 0 0 1 19.93 11H22v2h-2.07A8.006 8.006 0 0 1 13 16.93zM12 8a4 4 0 1 0 4 4 4.005 4.005 0 0 0-4-4z" />
      </svg>
    ),
    onDismount() {
      window.removeEventListener("decky-chromium-browser-ready", onReady);
      try { unregister?.(); } catch {}
    },
  };
});
