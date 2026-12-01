import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { fileStem } from "../format";
import type {
  AppSettings, BlendInfo, EnhanceSettings, Estimate, ExportPreset, Job, JobSpec, OutputSettings, RenderSettings, Template,
} from "../types";
import { BlendSection } from "./BlendSection";
import { EnhanceSection } from "./EnhanceSection";
import { OutputSection } from "./OutputSection";
import { QueuePanel } from "./QueuePanel";
import { fileFpsOf } from "./RenderOutputFields";
import { SummaryBar } from "./SummaryBar";
import { TemplateSection } from "./TemplateSection";
import { useToast } from "./ui";

export const EMPTY_RENDER: RenderSettings = {
  samples: null, resolution_percent: null, resolution_x: null, resolution_y: null, fps: null,
  simplify_subdivision: null, shadow_resolution_scale: null,
  raytracing: null, frame_start: null, frame_end: null, backend: "vulkan", extra: {},
};
export const DEFAULT_ENHANCE: EnhanceSettings = { scale: 1, model: "animevideo", fps: null, fix_cuts: true };

// The form is remembered in this browser between visits (only a convenience: nothing breaks without it).
const STORAGE_KEY = "render-studio.form";
interface SavedForm {
  blendPath: string;
  templateId: string;
  render: RenderSettings;
  enhance: EnhanceSettings;
  customized: boolean;
  output: Omit<OutputSettings, "filename">;
}

function loadSaved(): Partial<SavedForm> {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function CreateView({ settings, queue }: { settings: AppSettings | null; queue: Job[] }) {
  const toast = useToast();
  const saved = useMemo(loadSaved, []);
  const [blendPath, setBlendPath] = useState(saved.blendPath ?? "");
  const [blend, setBlend] = useState<BlendInfo | null>(null);
  const [blendError, setBlendError] = useState<string | null>(null);
  const [blendLoading, setBlendLoading] = useState(false);
  const blendRequest = useRef(0);

  const [templates, setTemplates] = useState<Template[]>([]);
  const [templateId, setTemplateId] = useState(saved.templateId ?? "fast");
  const [render, setRender] = useState<RenderSettings>({ ...EMPTY_RENDER, ...saved.render });
  const [enhance, setEnhance] = useState<EnhanceSettings>({ ...DEFAULT_ENHANCE, ...saved.enhance });
  const [customized, setCustomized] = useState(saved.customized ?? false);

  const [output, setOutput] = useState<OutputSettings>({
    folder: saved.output?.folder ?? "", filename: "",
    quality: saved.output?.quality ?? "HIGH", keep_frames: saved.output?.keep_frames ?? false,
    exports: saved.output?.exports?.length ? saved.output.exports : [{ preset: "original", fit: "crop" }],
  });
  const [presets, setPresets] = useState<ExportPreset[]>([]);
  const [maxFps, setMaxFps] = useState(60);
  const [filenameTouched, setFilenameTouched] = useState(false);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [estimateError, setEstimateError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [renderAnyway, setRenderAnyway] = useState(false); // ignore red file-check problems

  const applyTemplate = useCallback((t: Template) => {
    setTemplateId(t.id);
    // the frame range belongs to this job, not to the template: keep it
    setRender((r) => ({ ...EMPTY_RENDER, ...t.render, extra: { ...t.render.extra }, frame_start: r.frame_start, frame_end: r.frame_end }));
    setEnhance({ ...DEFAULT_ENHANCE, ...t.enhance });
    setCustomized(false);
  }, []);

  const reloadTemplates = useCallback(async () => {
    const list = await api.templates();
    setTemplates(list);
    return list;
  }, []);

  useEffect(() => {
    reloadTemplates()
      .then((list) => {
        if (!saved.render) {
          const t = list.find((x) => x.id === templateId) ?? list[0];
          if (t) applyTemplate(t);
        }
      })
      .catch((e: Error) => toast(e.message, "error"));
    // run once on start
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    api.exports()
      .then((r) => {
        setPresets(r.presets);
        setMaxFps(r.platform_max_fps);
      })
      .catch((e: Error) => toast(e.message, "error"));
  }, [toast]);

  useEffect(() => {
    if (settings && !output.folder) setOutput((o) => ({ ...o, folder: settings.default_output_dir }));
  }, [settings, output.folder]);

  const loadBlend = useCallback(async (raw: string) => {
    const path = raw.trim().replace(/^"(.*)"$/, "$1"); // Explorer's "Copy as path" adds quotes
    const request = ++blendRequest.current;
    setBlendPath(path);
    setBlend(null);
    setBlendError(null);
    setEstimate(null);
    setRenderAnyway(false);
    if (!path) return;
    setBlendLoading(true);
    try {
      const info = await api.blend(path);
      if (request === blendRequest.current) setBlend(info);
    } catch (e) {
      if (request === blendRequest.current) setBlendError((e as Error).message);
    } finally {
      if (request === blendRequest.current) setBlendLoading(false);
    }
  }, []);

  useEffect(() => {
    if (saved.blendPath) loadBlend(saved.blendPath);
  }, [saved.blendPath, loadBlend]);

  const clearBlend = () => {
    blendRequest.current++; // ignore a file read that is still on its way
    setBlendPath("");
    setBlend(null);
    setBlendError(null);
    setBlendLoading(false);
    setEstimate(null);
    setEstimateError(null);
    setRenderAnyway(false);
    setFilenameTouched(false);
    setRender((r) => ({ ...r, frame_start: null, frame_end: null })); // frame range belongs to the file
  };

  const fileFps = fileFpsOf(blend);
  const renderFps = render.fps ?? fileFps;

  const updateRender = (patch: Partial<RenderSettings>, isCustomization = true) => {
    setRender((r) => ({ ...r, ...patch }));
    if ("fps" in patch) {
      // the AI frame rate (section 3) builds on the render's: switch it off if it's no longer higher
      const newFps = patch.fps ?? fileFps;
      setEnhance((e) => (e.fps != null && e.fps <= newFps + 0.01 ? { ...e, fps: null } : e));
    }
    if (isCustomization) setCustomized(true);
  };
  const updateEnhance = (patch: Partial<EnhanceSettings>) => {
    setEnhance((e) => ({ ...e, ...patch }));
    setCustomized(true);
  };

  // Suggested file name, e.g. pixel_hair_fixed_2x_60fps
  const finalFps = enhance.fps && enhance.fps > renderFps + 0.01 ? enhance.fps
    : render.fps && Math.abs(render.fps - fileFps) > 0.01 ? render.fps : null;
  const autoName = blend
    ? `${fileStem(blendPath)}${enhance.scale > 1 ? `_${enhance.scale}x` : ""}${finalFps ? `_${finalFps}fps` : ""}`
    : "";
  useEffect(() => {
    if (!filenameTouched) setOutput((o) => ({ ...o, filename: autoName }));
  }, [autoName, filenameTouched]);

  const template = templates.find((t) => t.id === templateId);
  const spec: JobSpec = {
    blend_file: blendPath,
    template_id: templateId,
    template_name: template ? (customized ? `${template.name} (customized)` : template.name) : null,
    render,
    enhance,
    output,
    ignore_check_errors: renderAnyway,
  };

  // Live estimate (debounced) whenever the settings change
  const specKey = JSON.stringify(spec);
  useEffect(() => {
    if (!blend) return;
    const timer = window.setTimeout(async () => {
      try {
        const probe = { ...spec, output: { ...output, filename: output.filename || "video", folder: output.folder || "." } };
        setEstimate(await api.estimate(probe));
        setEstimateError(null);
      } catch (e) {
        setEstimate(null);
        setEstimateError((e as Error).message);
      }
    }, 350);
    return () => window.clearTimeout(timer);
    // specKey captures every field of spec
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [specKey, blend]);

  useEffect(() => {
    try {
      const form: SavedForm = {
        blendPath, templateId, render, enhance, customized,
        output: { folder: output.folder, quality: output.quality, keep_frames: output.keep_frames, exports: output.exports },
      };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(form));
    } catch {
      /* storage unavailable: the form just won't be remembered */
    }
  }, [blendPath, templateId, render, enhance, customized, output.folder, output.quality, output.keep_frames, output.exports]);

  const running = queue.find((j) => j.status === "running");
  const blockers = (blend?.checks ?? []).filter((c) => c.level === "error");
  const canSubmit = !!blend && !!estimate && !estimateError && !!output.folder.trim() && !!output.filename.trim()
    && (!blockers.length || renderAnyway);

  const submit = async () => {
    setSubmitting(true);
    try {
      const job = await api.createJob(spec);
      toast(running ? `"${job.name}" was added to the queue.` : `"${job.name}" started.`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  const clearBlockedReason = running ? "Can't clear while a render is running"
    : blendLoading ? "Wait until the file has been read"
    : submitting ? "Wait until the job has been added" : null;

  return (
    <div className="create-layout">
      <div className="create-form">
        <BlendSection path={blendPath} blend={blend} loading={blendLoading} error={blendError} onLoad={loadBlend}
                      onClear={clearBlend} clearBlockedReason={clearBlockedReason} />
        <TemplateSection
          templates={templates}
          selectedId={templateId}
          customized={customized}
          render={render}
          enhance={enhance}
          blend={blend}
          onSelect={applyTemplate}
          onRenderChange={updateRender}
          onSaved={async (t) => {
            await reloadTemplates();
            setTemplateId(t.id);
            setCustomized(false);
          }}
          onDeleted={async (id) => {
            const list = await reloadTemplates();
            if (id === templateId) applyTemplate(list[0]);
          }}
        />
        <EnhanceSection enhance={enhance} renderFps={renderFps} plan={estimate?.plan ?? null} onChange={updateEnhance} />
        <OutputSection
          output={output}
          estimate={estimate}
          presets={presets}
          maxFps={maxFps}
          frame={estimate ? [estimate.plan.out_width, estimate.plan.out_height] : null}
          onChange={(patch) => setOutput((o) => ({ ...o, ...patch }))}
          onFilenameEdited={() => setFilenameTouched(true)}
        />
      </div>
      {/* Right column: what's running, then the estimate and Start button for the job set up on the left */}
      <aside className="side-panel">
        <QueuePanel queue={queue}>
          <SummaryBar
            blendReady={!!blend}
            estimate={estimate}
            error={estimateError}
            running={running ?? null}
            blockers={renderAnyway ? [] : blockers}
            exportNames={Object.fromEntries(presets.map((p) => [p.id, p.name]))}
            onRenderAnyway={() => setRenderAnyway(true)}
            canSubmit={canSubmit}
            submitting={submitting}
            onSubmit={submit}
          />
        </QueuePanel>
      </aside>
    </div>
  );
}
