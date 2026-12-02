import { useState } from "react"
import "./visual.css"
import 'leaflet/dist/leaflet.css'
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet'
import MapMarkers from './MapMarkers.jsx'
import DataList from './DataList.jsx'
import QuickCreate from './QuickCreate.jsx'
import UploadPanel from './UploadPanel.jsx'

const VISUAL_ACTIONS = [{"id": "int_b8186fe6a6e9", "action": "submit", "endpoint": "/api/v1/users/login", "method": "POST", "targetPageId": ""}, {"id": "int_4aa4d2745025", "action": "call_api", "endpoint": "/api/v1/inspection-tasks/{task_id}/image-records", "method": "POST", "targetPageId": ""}];

function showVisualToast(message) {
  let toast = document.getElementById('vibe-action-toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'vibe-action-toast';
    toast.setAttribute('role', 'status');
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.dataset.vibeActionStatus = 'success';
}

async function runVisualAction(actionId, payload) {
  const action = VISUAL_ACTIONS.find((item) => item.id === actionId);
  if (!action) return;
  if (action.action === 'navigate' && action.endpoint) {
    window.location.assign(action.endpoint);
    return;
  }
  if (action.endpoint) {
    try {
      const response = await fetch(action.endpoint, {
        method: action.method || 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: action.method === 'GET' ? undefined : JSON.stringify(payload || {}),
      });
      if (!response.ok) {
        console.error('[visual-action] failed', action.id, response.status);
        return;
      }
      if (action.method === 'POST') {
        showVisualToast('提交成功');
        window.dispatchEvent(new CustomEvent('vibe-action-success', {
          detail: { actionId: action.id, endpoint: action.endpoint },
        }));
      }
    } catch (error) {
      console.error('[visual-action] request failed', action.id, error);
    }
    return;
  }
  console.info('[visual-action]', action.id, action.action);
}

function submitVisualForm(event, actionId) {
  event.preventDefault();
  const payload = {};
  new FormData(event.currentTarget).forEach((value, key) => {
    if (typeof value === 'string' && value) payload[key] = value;
  });
  return runVisualAction(actionId, payload);
}

function PageGIS({ onNavigate }) {
  return (
    <>
      <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_4f2355ffeab79e434548" data-node-id="nd_4f2355ffeab79e434548" data-source="src/App.jsx:68" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
        <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_da6dbced5b6d012022cb" data-node-id="nd_da6dbced5b6d012022cb" data-source="src/App.jsx:69" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_41afe1f1839d90f6d2b0" data-node-id="nd_41afe1f1839d90f6d2b0" data-source="src/App.jsx:70" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_0ec2a7e0eaebb6662699" data-node-id="nd_0ec2a7e0eaebb6662699" data-source="src/App.jsx:73" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_98934dfa68c99af5bd78" data-node-id="nd_98934dfa68c99af5bd78" data-source="src/App.jsx:76" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
          </p>
        </section>
        <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_6478081559f515d3f4bc" data-node-id="nd_6478081559f515d3f4bc" data-source="src/App.jsx:80" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
          <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_dcaabf8f555217c7e7bc" data-node-id="nd_dcaabf8f555217c7e7bc" data-source="src/App.jsx:81" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_5fd4c41434ee86af5542" data-node-id="nd_5fd4c41434ee86af5542" data-source="src/App.jsx:82" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"导航"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_9c6be8e9451249921d9d" data-node-id="nd_9c6be8e9451249921d9d" data-source="src/App.jsx:85" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"GIS 任务管理平台"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_4cf2a5ab5fbef4898714" data-node-id="nd_4cf2a5ab5fbef4898714" data-source="src/App.jsx:88" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"登录页"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_ea2086625f9e604b92c5" data-node-id="nd_ea2086625f9e604b92c5" data-source="src/App.jsx:91" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"GIS地图总览"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_b12a97fbb133190cf8f5" data-node-id="nd_b12a97fbb133190cf8f5" data-source="src/App.jsx:94" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"设施点位管理"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_c4737580e4bba3de7417" data-node-id="nd_c4737580e4bba3de7417" data-source="src/App.jsx:97" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"巡检任务工单"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_e2def42cb258c082d93a" data-node-id="nd_e2def42cb258c082d93a" data-source="src/App.jsx:100" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"影像记录"}
            </p>
          </section>
          <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_c7df5a65ce2f8197a4b5" data-node-id="nd_c7df5a65ce2f8197a4b5" data-source="src/App.jsx:104" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <div className={"visual-node visual-grid rounded-xl border bg-white grid grid-cols-3 gap-[12px] p-[16px]"} data-oid="oid_nd_0d509aef4854ec1734f9" data-node-id="nd_0d509aef4854ec1734f9" data-source="src/App.jsx:105" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
              <section className={"visual-node visual-section rounded-lg bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[4px] p-[16px]"} data-oid="oid_nd_63f70e8a917b5df77ddc" data-node-id="nd_63f70e8a917b5df77ddc" data-source="src/App.jsx:106" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-2xl font-semibold text-slate-900 block"} data-oid="oid_nd_703a5342c487b58faec9" data-node-id="nd_703a5342c487b58faec9" data-source="src/App.jsx:107" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"—"}
                </p>
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-xs text-slate-500 block"} data-oid="oid_nd_568451d83d6d26a310e4" data-node-id="nd_568451d83d6d26a310e4" data-source="src/App.jsx:110" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"核心指标"}
                </p>
              </section>
              <section className={"visual-node visual-section rounded-lg bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[4px] p-[16px]"} data-oid="oid_nd_89ae2acbf87e1a6b133e" data-node-id="nd_89ae2acbf87e1a6b133e" data-source="src/App.jsx:114" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-2xl font-semibold text-slate-900 block"} data-oid="oid_nd_727f6371c94205fa72fd" data-node-id="nd_727f6371c94205fa72fd" data-source="src/App.jsx:115" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"—"}
                </p>
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-xs text-slate-500 block"} data-oid="oid_nd_f3c8b86d1c9de5a25d4d" data-node-id="nd_f3c8b86d1c9de5a25d4d" data-source="src/App.jsx:118" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"本月新增"}
                </p>
              </section>
              <section className={"visual-node visual-section rounded-lg bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[4px] p-[16px]"} data-oid="oid_nd_1c19c2156a8beb1f3040" data-node-id="nd_1c19c2156a8beb1f3040" data-source="src/App.jsx:122" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-2xl font-semibold text-slate-900 block"} data-oid="oid_nd_ffc5bdf5e258fc475bc3" data-node-id="nd_ffc5bdf5e258fc475bc3" data-source="src/App.jsx:123" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"—"}
                </p>
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-xs text-slate-500 block"} data-oid="oid_nd_9bca5db72418223cf162" data-node-id="nd_9bca5db72418223cf162" data-source="src/App.jsx:126" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"完成率"}
                </p>
              </section>
            </div>
          </section>
        </div>
      </main>
      <DataList endpoint="/api/v1/users" />
      <QuickCreate endpoint="/api/v1/users" fields={["username", "password_hash", "role", "is_active"]} />
      <DataList endpoint="/api/v1/facility-points" />
      <QuickCreate endpoint="/api/v1/facility-points" fields={["name", "location_type", "longitude", "latitude", "status", "created_by"]} />
    </>
  )
}

function PagePage2({ onNavigate }) {
  return (
    <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_4bdf0db251d4818400d9" data-node-id="nd_4bdf0db251d4818400d9" data-source="src/App.jsx:144" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
      <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_1ad712723ae1e5466b0d" data-node-id="nd_1ad712723ae1e5466b0d" data-source="src/App.jsx:145" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_04d6bf6155543c2e053a" data-node-id="nd_04d6bf6155543c2e053a" data-source="src/App.jsx:146" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_9e6ffd3dd868d1d6fc4d" data-node-id="nd_9e6ffd3dd868d1d6fc4d" data-source="src/App.jsx:149" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"登录页"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_727359bccc27d652f311" data-node-id="nd_727359bccc27d652f311" data-source="src/App.jsx:152" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
        </p>
      </section>
      <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_a07600fd6dd1e0a6ecf5" data-node-id="nd_a07600fd6dd1e0a6ecf5" data-source="src/App.jsx:156" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
        <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_9944f8ee0a1daf98f4aa" data-node-id="nd_9944f8ee0a1daf98f4aa" data-source="src/App.jsx:157" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_ffba3bb80ad896905640" data-node-id="nd_ffba3bb80ad896905640" data-source="src/App.jsx:158" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"导航"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_f3176bd95fc12d815b68" data-node-id="nd_f3176bd95fc12d815b68" data-source="src/App.jsx:161" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_d26ca76c4d1e626c052d" data-node-id="nd_d26ca76c4d1e626c052d" data-source="src/App.jsx:164" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"登录页"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_51bf05a6716497d6dafc" data-node-id="nd_51bf05a6716497d6dafc" data-source="src/App.jsx:167" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS地图总览"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_3b49e0a4db2e7b8eb89a" data-node-id="nd_3b49e0a4db2e7b8eb89a" data-source="src/App.jsx:170" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"设施点位管理"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_b182b62d13c266525ac4" data-node-id="nd_b182b62d13c266525ac4" data-source="src/App.jsx:173" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"巡检任务工单"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_dd271fdf652d5d085c9b" data-node-id="nd_dd271fdf652d5d085c9b" data-source="src/App.jsx:176" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"影像记录"}
          </p>
        </section>
        <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_abeb1d821c1404e5332e" data-node-id="nd_abeb1d821c1404e5332e" data-source="src/App.jsx:180" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_2783a98418f48fb22001" data-node-id="nd_2783a98418f48fb22001" data-source="src/App.jsx:181" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => submitVisualForm(event, "int_b8186fe6a6e9")}>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_63d478b9f076d07f498b" data-node-id="nd_63d478b9f076d07f498b" data-source="src/App.jsx:182" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"LoginForm"}
            </p>
            <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_741e57ec10dd7305e74f" data-node-id="nd_741e57ec10dd7305e74f" data-source="src/App.jsx:185" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入username"} type="text" placeholder={"请输入username"} name={"username"} />
            <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_ae109b3e56ef13beb679" data-node-id="nd_ae109b3e56ef13beb679" data-source="src/App.jsx:186" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入password"} type="text" placeholder={"请输入password"} name={"password"} />
            <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_076c154999486702e8ee" data-node-id="nd_076c154999486702e8ee" data-source="src/App.jsx:187" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
              {"提交LoginForm"}
            </button>
          </form>
        </section>
      </div>
    </main>
  )
}

function PageGIS3({ onNavigate }) {
  return (
    <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_32ed7790b9b6d1853e00" data-node-id="nd_32ed7790b9b6d1853e00" data-source="src/App.jsx:199" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
      <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_3ba833e24abcf97ae188" data-node-id="nd_3ba833e24abcf97ae188" data-source="src/App.jsx:200" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_9e10602d0a4a7f6b6992" data-node-id="nd_9e10602d0a4a7f6b6992" data-source="src/App.jsx:201" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_7884f4a7104889a7c864" data-node-id="nd_7884f4a7104889a7c864" data-source="src/App.jsx:204" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS地图总览"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_32531e5b711cbe8ea4c6" data-node-id="nd_32531e5b711cbe8ea4c6" data-source="src/App.jsx:207" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
        </p>
      </section>
      <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_aaa241ad051bdea43c1b" data-node-id="nd_aaa241ad051bdea43c1b" data-source="src/App.jsx:211" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
        <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_e8e4d61cf1c249c5f882" data-node-id="nd_e8e4d61cf1c249c5f882" data-source="src/App.jsx:212" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_2803771fbcf7e200577c" data-node-id="nd_2803771fbcf7e200577c" data-source="src/App.jsx:213" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"导航"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_b330737e017b9553e91e" data-node-id="nd_b330737e017b9553e91e" data-source="src/App.jsx:216" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_673c4a9c5428396981d8" data-node-id="nd_673c4a9c5428396981d8" data-source="src/App.jsx:219" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"登录页"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_666e111dd94d3f3a9217" data-node-id="nd_666e111dd94d3f3a9217" data-source="src/App.jsx:222" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS地图总览"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_01a11dfabea7e787c0ec" data-node-id="nd_01a11dfabea7e787c0ec" data-source="src/App.jsx:225" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"设施点位管理"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_da2ce16d1f5a85eb8f64" data-node-id="nd_da2ce16d1f5a85eb8f64" data-source="src/App.jsx:228" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"巡检任务工单"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_dd709cb841396f63361f" data-node-id="nd_dd709cb841396f63361f" data-source="src/App.jsx:231" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"影像记录"}
          </p>
        </section>
        <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_cc09e3d96c7f4d52062d" data-node-id="nd_cc09e3d96c7f4d52062d" data-source="src/App.jsx:235" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <section className={"visual-node visual-section grid grid-cols-2 gap-[16px] p-[0px]"} data-oid="oid_nd_4864b90a4c97b4d5f51f" data-node-id="nd_4864b90a4c97b4d5f51f" data-source="src/App.jsx:236" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <div className={"visual-node visual-component rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[8px] p-[16px]"} data-oid="oid_nd_49e878612f7a0bc4b418" data-node-id="nd_49e878612f7a0bc4b418" data-source="src/App.jsx:237" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="component">
              <MapContainer center={[39.9042, 116.4074]} zoom={12} style={{ height: 360, width: '100%' }}>
                <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <MapMarkers endpoint="/api/v1/facility-points" />
              </MapContainer>
              <div hidden>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_5ec4aa1793896f9eeaa9" data-node-id="nd_5ec4aa1793896f9eeaa9" data-source="src/App.jsx:243" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"MapCanvas"}
              </p>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_9e40e7ea0da4a9a61fa0" data-node-id="nd_9e40e7ea0da4a9a61fa0" data-source="src/App.jsx:246" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"地图底图与设施点/巡检路线图层渲染"}
              </p>
              </div>
            </div>
            <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_2d628748b8328be6244b" data-node-id="nd_2d628748b8328be6244b" data-source="src/App.jsx:251" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
              {"MapLayerSwitch"}
            </button>
          </section>
          <section className={"visual-node visual-section grid grid-cols-2 gap-[16px] p-[0px]"} data-oid="oid_nd_59c47db49f0d6d87cb07" data-node-id="nd_59c47db49f0d6d87cb07" data-source="src/App.jsx:255" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_f0ea0b3440d2cee24ce0" data-node-id="nd_f0ea0b3440d2cee24ce0" data-source="src/App.jsx:256" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => event.preventDefault()}>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_92d30d213809636abca1" data-node-id="nd_92d30d213809636abca1" data-source="src/App.jsx:257" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"FacilityFilterBar"}
              </p>
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_980566ec85d38c6c8469" data-node-id="nd_980566ec85d38c6c8469" data-source="src/App.jsx:260" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入type"} type="text" placeholder={"请输入type"} name={"type"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_174f09f0ae51465ee4c5" data-node-id="nd_174f09f0ae51465ee4c5" data-source="src/App.jsx:261" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入status"} type="text" placeholder={"请输入status"} name={"status"} />
              <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_ed5571e72dcb38ecc972" data-node-id="nd_ed5571e72dcb38ecc972" data-source="src/App.jsx:262" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
                {"提交FacilityFilterBar"}
              </button>
            </form>
            <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_84d3a772d5b983dedd3f" data-node-id="nd_84d3a772d5b983dedd3f" data-source="src/App.jsx:266" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => event.preventDefault()}>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_93240c6e096bffadffc6" data-node-id="nd_93240c6e096bffadffc6" data-source="src/App.jsx:267" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"SpatialQueryPanel"}
              </p>
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_27d1935d20232b25a7ff" data-node-id="nd_27d1935d20232b25a7ff" data-source="src/App.jsx:270" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入center_lat"} type="text" placeholder={"请输入center_lat"} name={"center_lat"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_93c72f18994af1b8ddb7" data-node-id="nd_93c72f18994af1b8ddb7" data-source="src/App.jsx:271" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入center_lng"} type="text" placeholder={"请输入center_lng"} name={"center_lng"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_1197e43a37db499336b9" data-node-id="nd_1197e43a37db499336b9" data-source="src/App.jsx:272" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入radius"} type="text" placeholder={"请输入radius"} name={"radius"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_1f2717ac53ca0ed00b6d" data-node-id="nd_1f2717ac53ca0ed00b6d" data-source="src/App.jsx:273" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入bbox"} type="text" placeholder={"请输入bbox"} name={"bbox"} />
              <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_44867317bd0247d902f1" data-node-id="nd_44867317bd0247d902f1" data-source="src/App.jsx:274" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
                {"提交SpatialQueryPanel"}
              </button>
            </form>
          </section>
          <ul className={"visual-node visual-list m-0 list-none p-0 rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[8px] p-[16px]"} data-oid="oid_nd_dab43aa913dc7b4a2244" data-node-id="nd_dab43aa913dc7b4a2244" data-source="src/App.jsx:279" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="list">
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_09f8cbf2df30034e8dd1" data-node-id="nd_09f8cbf2df30034e8dd1" data-source="src/App.jsx:280" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"NearbyFacilityList"}
            </p>
            <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_7696fa9ee3bb869f89b7" data-node-id="nd_7696fa9ee3bb869f89b7" data-source="src/App.jsx:283" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_72039b06103876baf8ae" data-node-id="nd_72039b06103876baf8ae" data-source="src/App.jsx:284" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"东区雨水井盖"}
              </p>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_83cd41e401661525b015" data-node-id="nd_83cd41e401661525b015" data-source="src/App.jsx:287" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"井盖"}
              </p>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_96e3eb80a59fcc3dca47" data-node-id="nd_96e3eb80a59fcc3dca47" data-source="src/App.jsx:290" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"正常"}
              </p>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_88003f9605bfde932597" data-node-id="nd_88003f9605bfde932597" data-source="src/App.jsx:293" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"120m"}
              </p>
            </div>
          </ul>
        </section>
      </div>
    </main>
  )
}

function PagePage4({ onNavigate }) {
  return (
    <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_07a87dced6d4ece32b22" data-node-id="nd_07a87dced6d4ece32b22" data-source="src/App.jsx:306" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
      <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_7544c73fa6262e895875" data-node-id="nd_7544c73fa6262e895875" data-source="src/App.jsx:307" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_5a24443aa5c51130c06a" data-node-id="nd_5a24443aa5c51130c06a" data-source="src/App.jsx:308" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_f50f5c26c5f1ecfe9580" data-node-id="nd_f50f5c26c5f1ecfe9580" data-source="src/App.jsx:311" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"设施点位管理"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_4bc519731f42d5dbbb36" data-node-id="nd_4bc519731f42d5dbbb36" data-source="src/App.jsx:314" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
        </p>
      </section>
      <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_c27a4f1386b40e5e95a9" data-node-id="nd_c27a4f1386b40e5e95a9" data-source="src/App.jsx:318" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
        <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_e42b8722f4de504b6717" data-node-id="nd_e42b8722f4de504b6717" data-source="src/App.jsx:319" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_5043e800680edac1659f" data-node-id="nd_5043e800680edac1659f" data-source="src/App.jsx:320" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"导航"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_d5e622d41fbf95ad3c6a" data-node-id="nd_d5e622d41fbf95ad3c6a" data-source="src/App.jsx:323" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_8710adf1a9e3a9f7f215" data-node-id="nd_8710adf1a9e3a9f7f215" data-source="src/App.jsx:326" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"登录页"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_7635e464b287ad897a32" data-node-id="nd_7635e464b287ad897a32" data-source="src/App.jsx:329" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS地图总览"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_9fb4f10889ad3042aba2" data-node-id="nd_9fb4f10889ad3042aba2" data-source="src/App.jsx:332" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"设施点位管理"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_657258fefb06b1dac517" data-node-id="nd_657258fefb06b1dac517" data-source="src/App.jsx:335" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"巡检任务工单"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_cfd7526434d89d2e833f" data-node-id="nd_cfd7526434d89d2e833f" data-source="src/App.jsx:338" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"影像记录"}
          </p>
        </section>
        <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_f6e46c41c2284592c509" data-node-id="nd_f6e46c41c2284592c509" data-source="src/App.jsx:342" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <section className={"visual-node visual-section grid grid-cols-2 gap-[16px] p-[0px]"} data-oid="oid_nd_96beaeb2847d80c06b97" data-node-id="nd_96beaeb2847d80c06b97" data-source="src/App.jsx:343" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <table className={"visual-node visual-table w-full border-collapse rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[8px] p-[16px]"} data-oid="oid_nd_27f121bdd30ef2a3885a" data-node-id="nd_27f121bdd30ef2a3885a" data-source="src/App.jsx:344" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="table">
              <tbody>
              {__VIBE_REPEAT_ND_27F121BDD30EF2A3885A.map((_, index) => (
                <tr key={String(index)} className="visual-repeat-item" data-repeat-template="oid_nd_27f121bdd30ef2a3885a" data-repeat-index={index}>
                  <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_9562cb63ceec002f46ed" data-node-id="nd_9562cb63ceec002f46ed" data-source="src/App.jsx:348" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                    {"FacilityTable"}
                  </p>
                  <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_1e104e69a2c4e4a2b467" data-node-id="nd_1e104e69a2c4e4a2b467" data-source="src/App.jsx:351" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_50c34c915b8bcda50499" data-node-id="nd_50c34c915b8bcda50499" data-source="src/App.jsx:352" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"名称"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_9a1abe81e851562d167a" data-node-id="nd_9a1abe81e851562d167a" data-source="src/App.jsx:355" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"类型"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_48418986bd68f022cfb8" data-node-id="nd_48418986bd68f022cfb8" data-source="src/App.jsx:358" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"状态"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_8532f72e9e3144697c74" data-node-id="nd_8532f72e9e3144697c74" data-source="src/App.jsx:361" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"经度"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_175bb54bfcaeb616c995" data-node-id="nd_175bb54bfcaeb616c995" data-source="src/App.jsx:364" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"纬度"}
                    </p>
                  </div>
                  <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_24178e002b2a645fd016" data-node-id="nd_24178e002b2a645fd016" data-source="src/App.jsx:368" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_90a6858cfd8b185b3150" data-node-id="nd_90a6858cfd8b185b3150" data-source="src/App.jsx:369" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"东区雨水井盖"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_f8270299e8f3c33fa766" data-node-id="nd_f8270299e8f3c33fa766" data-source="src/App.jsx:372" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"井盖"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_59f9af7529588896beec" data-node-id="nd_59f9af7529588896beec" data-source="src/App.jsx:375" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"正常"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_7dcadaa70dcf56cc2e73" data-node-id="nd_7dcadaa70dcf56cc2e73" data-source="src/App.jsx:378" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"116.391"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_4401a97a1a198db833ff" data-node-id="nd_4401a97a1a198db833ff" data-source="src/App.jsx:381" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"39.907"}
                    </p>
                  </div>
                  <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_99c5e6e5b9a208da0655" data-node-id="nd_99c5e6e5b9a208da0655" data-source="src/App.jsx:385" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_2769943731258ea6b187" data-node-id="nd_2769943731258ea6b187" data-source="src/App.jsx:386" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"西区路灯"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_9b17dece20b41aa2eab7" data-node-id="nd_9b17dece20b41aa2eab7" data-source="src/App.jsx:389" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"路灯"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_c57a7a04f6e4f49400d9" data-node-id="nd_c57a7a04f6e4f49400d9" data-source="src/App.jsx:392" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"故障"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_3e95ded4f309e83aedd1" data-node-id="nd_3e95ded4f309e83aedd1" data-source="src/App.jsx:395" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"116.381"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_79a4ed3313f7f4a3e4d3" data-node-id="nd_79a4ed3313f7f4a3e4d3" data-source="src/App.jsx:398" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"39.913"}
                    </p>
                  </div>
                </tr>
              ))}
              </tbody>
            </table>
            <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_86ec0ed6e42e6a8038f9" data-node-id="nd_86ec0ed6e42e6a8038f9" data-source="src/App.jsx:406" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => event.preventDefault()}>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_0d0c75ad1d633a7d7de6" data-node-id="nd_0d0c75ad1d633a7d7de6" data-source="src/App.jsx:407" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"FacilityForm"}
              </p>
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_ecb3aa9bd199faa232a4" data-node-id="nd_ecb3aa9bd199faa232a4" data-source="src/App.jsx:410" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入name"} type="text" placeholder={"请输入name"} name={"name"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_640a15295f90581e0d85" data-node-id="nd_640a15295f90581e0d85" data-source="src/App.jsx:411" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入type"} type="text" placeholder={"请输入type"} name={"type"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_1b10b4737915be28802b" data-node-id="nd_1b10b4737915be28802b" data-source="src/App.jsx:412" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入status"} type="text" placeholder={"请输入status"} name={"status"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_ed8e9288af127f3f8d6a" data-node-id="nd_ed8e9288af127f3f8d6a" data-source="src/App.jsx:413" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入longitude"} type="text" placeholder={"请输入longitude"} name={"longitude"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_bc92e5fa3824900720ca" data-node-id="nd_bc92e5fa3824900720ca" data-source="src/App.jsx:414" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入latitude"} type="text" placeholder={"请输入latitude"} name={"latitude"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_b886f0e80352abb3fe89" data-node-id="nd_b886f0e80352abb3fe89" data-source="src/App.jsx:415" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入address"} type="text" placeholder={"请输入address"} name={"address"} />
              <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_11c19acf7b3959c634d0" data-node-id="nd_11c19acf7b3959c634d0" data-source="src/App.jsx:416" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
                {"提交FacilityForm"}
              </button>
            </form>
          </section>
        </section>
      </div>
    </main>
  )
}

function PagePage5({ onNavigate }) {
  return (
    <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_8efd504d5da3748e1d4c" data-node-id="nd_8efd504d5da3748e1d4c" data-source="src/App.jsx:429" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
      <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_604e62b0fb02ca948058" data-node-id="nd_604e62b0fb02ca948058" data-source="src/App.jsx:430" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_a169b065e4645a2a1f76" data-node-id="nd_a169b065e4645a2a1f76" data-source="src/App.jsx:431" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_d58503593c3803835d83" data-node-id="nd_d58503593c3803835d83" data-source="src/App.jsx:434" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"巡检任务工单"}
        </p>
        <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_3f1f55e593dbc84d6b80" data-node-id="nd_3f1f55e593dbc84d6b80" data-source="src/App.jsx:437" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
          {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
        </p>
      </section>
      <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_a00b5371f17db62ee510" data-node-id="nd_a00b5371f17db62ee510" data-source="src/App.jsx:441" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
        <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_12cec6ec5ecba8e97176" data-node-id="nd_12cec6ec5ecba8e97176" data-source="src/App.jsx:442" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_b49b68d3f3b77cbc55e5" data-node-id="nd_b49b68d3f3b77cbc55e5" data-source="src/App.jsx:443" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"导航"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_5a29d4096c99c0ab6ca7" data-node-id="nd_5a29d4096c99c0ab6ca7" data-source="src/App.jsx:446" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_89c4e7fa8693dd819c02" data-node-id="nd_89c4e7fa8693dd819c02" data-source="src/App.jsx:449" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"登录页"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_0348783043363a689026" data-node-id="nd_0348783043363a689026" data-source="src/App.jsx:452" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS地图总览"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_443d636fb69a00d0f1d1" data-node-id="nd_443d636fb69a00d0f1d1" data-source="src/App.jsx:455" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"设施点位管理"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_76ff8dcc695e45301646" data-node-id="nd_76ff8dcc695e45301646" data-source="src/App.jsx:458" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"巡检任务工单"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_44bdc63d78a21f389cb5" data-node-id="nd_44bdc63d78a21f389cb5" data-source="src/App.jsx:461" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"影像记录"}
          </p>
        </section>
        <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_71d56062eb3f2a52f08e" data-node-id="nd_71d56062eb3f2a52f08e" data-source="src/App.jsx:465" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <section className={"visual-node visual-section grid grid-cols-2 gap-[16px] p-[0px]"} data-oid="oid_nd_ae39471b62c73375ae9f" data-node-id="nd_ae39471b62c73375ae9f" data-source="src/App.jsx:466" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <table className={"visual-node visual-table w-full border-collapse rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[8px] p-[16px]"} data-oid="oid_nd_13824823b52743ad19a5" data-node-id="nd_13824823b52743ad19a5" data-source="src/App.jsx:467" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="table">
              <tbody>
              {__VIBE_REPEAT_ND_13824823B52743AD19A5.map((_, index) => (
                <tr key={String(index)} className="visual-repeat-item" data-repeat-template="oid_nd_13824823b52743ad19a5" data-repeat-index={index}>
                  <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_3615bf36a09d3d38065e" data-node-id="nd_3615bf36a09d3d38065e" data-source="src/App.jsx:471" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                    {"TaskTable"}
                  </p>
                  <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_79e0b78ad55ccc7f4f33" data-node-id="nd_79e0b78ad55ccc7f4f33" data-source="src/App.jsx:474" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_66e294a17b5c0a4126a0" data-node-id="nd_66e294a17b5c0a4126a0" data-source="src/App.jsx:475" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"任务编号"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_1d6c35e3f5fde69919a9" data-node-id="nd_1d6c35e3f5fde69919a9" data-source="src/App.jsx:478" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"标题"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_c051246f4273f4bba86d" data-node-id="nd_c051246f4273f4bba86d" data-source="src/App.jsx:481" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"状态"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_dc03aa551f7662eee1a8" data-node-id="nd_dc03aa551f7662eee1a8" data-source="src/App.jsx:484" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"负责人"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_5eaa3aefff4606df8b92" data-node-id="nd_5eaa3aefff4606df8b92" data-source="src/App.jsx:487" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"截止时间"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_41fe2ebe5ffcc04f746e" data-node-id="nd_41fe2ebe5ffcc04f746e" data-source="src/App.jsx:490" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"逾期"}
                    </p>
                  </div>
                  <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_aa9e09dc2f47bca49cbc" data-node-id="nd_aa9e09dc2f47bca49cbc" data-source="src/App.jsx:494" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_0f217cb0c6ca746d8881" data-node-id="nd_0f217cb0c6ca746d8881" data-source="src/App.jsx:495" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"TASK-20250101-001"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_6f2d1d357337a34572e8" data-node-id="nd_6f2d1d357337a34572e8" data-source="src/App.jsx:498" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"检查东区井盖"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_45b4ec9060accf6011f3" data-node-id="nd_45b4ec9060accf6011f3" data-source="src/App.jsx:501" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"待处理"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_79715e0c98c2afec58c1" data-node-id="nd_79715e0c98c2afec58c1" data-source="src/App.jsx:504" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"张三"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_935b1043d9b44071c4ef" data-node-id="nd_935b1043d9b44071c4ef" data-source="src/App.jsx:507" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"2025-01-03 18:00"}
                    </p>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_95f346a10cc464d1cfc6" data-node-id="nd_95f346a10cc464d1cfc6" data-source="src/App.jsx:510" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"否"}
                    </p>
                  </div>
                </tr>
              ))}
              </tbody>
            </table>
            <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_753c74500eede824434a" data-node-id="nd_753c74500eede824434a" data-source="src/App.jsx:518" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => event.preventDefault()}>
              <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_363521221392298fd79b" data-node-id="nd_363521221392298fd79b" data-source="src/App.jsx:519" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                {"TaskForm"}
              </p>
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_7a902db6964a7ffc49e4" data-node-id="nd_7a902db6964a7ffc49e4" data-source="src/App.jsx:522" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入title"} type="text" placeholder={"请输入title"} name={"title"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_17ce58ffb343661faa39" data-node-id="nd_17ce58ffb343661faa39" data-source="src/App.jsx:523" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入description"} type="text" placeholder={"请输入description"} name={"description"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_b5e0c2d4e0e40fc3261d" data-node-id="nd_b5e0c2d4e0e40fc3261d" data-source="src/App.jsx:524" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入facility_id"} type="text" placeholder={"请输入facility_id"} name={"facility_id"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_e11ce35694d0872c6290" data-node-id="nd_e11ce35694d0872c6290" data-source="src/App.jsx:525" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入assignee_id"} type="text" placeholder={"请输入assignee_id"} name={"assignee_id"} />
              <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_f149ec1c7fe44ecb177d" data-node-id="nd_f149ec1c7fe44ecb177d" data-source="src/App.jsx:526" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入due_at"} type="text" placeholder={"请输入due_at"} name={"due_at"} />
              <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_ac1deb8a80874ec44c03" data-node-id="nd_ac1deb8a80874ec44c03" data-source="src/App.jsx:527" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
                {"提交TaskForm"}
              </button>
            </form>
          </section>
          <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_b03752405ba78a03e25a" data-node-id="nd_b03752405ba78a03e25a" data-source="src/App.jsx:532" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
            {"TaskStatusActions"}
          </button>
        </section>
      </div>
    </main>
  )
}

function PagePage6({ onNavigate }) {
  return (
    <>
      <main className={"visual-node visual-page min-h-screen w-full bg-[var(--color-surface)] text-[var(--color-text)] bg-white block p-[32px] max-w-[1180px] mx-auto"} data-oid="oid_nd_ba363ac398e6cdd5c9e4" data-node-id="nd_ba363ac398e6cdd5c9e4" data-source="src/App.jsx:544" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="page">
        <section className={"visual-node visual-section rounded-xl border bg-white flex flex-row items-stretch justify-start flex-nowrap gap-[16px] p-[20px]"} data-oid="oid_nd_7ad90fd0eff84125ccd8" data-node-id="nd_7ad90fd0eff84125ccd8" data-source="src/App.jsx:545" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-base font-semibold text-slate-900 block"} data-oid="oid_nd_f4788016f082826ace59" data-node-id="nd_f4788016f082826ace59" data-source="src/App.jsx:546" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-500 block"} data-oid="oid_nd_7fc73fc03b737edbc8e8" data-node-id="nd_7fc73fc03b737edbc8e8" data-source="src/App.jsx:549" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"影像记录"}
          </p>
          <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-600 block"} data-oid="oid_nd_9fa3c29b8689332c2761" data-node-id="nd_9fa3c29b8689332c2761" data-source="src/App.jsx:552" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
            {"GIS 任务管理平台 · 登录页 · GIS地图总览 · 设施点位管理 · 巡检任务工单 · 影像记录"}
          </p>
        </section>
        <div className={"visual-node visual-grid grid grid-cols-2 gap-[24px] p-[24px_0px]"} data-oid="oid_nd_ed3d3fb06507f6cd873a" data-node-id="nd_ed3d3fb06507f6cd873a" data-source="src/App.jsx:556" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="grid">
          <section className={"visual-node visual-section rounded-xl border bg-slate-50 flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_9a6cd9857d6c8482b127" data-node-id="nd_9a6cd9857d6c8482b127" data-source="src/App.jsx:557" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_e5b6ea842fb48d193ed6" data-node-id="nd_e5b6ea842fb48d193ed6" data-source="src/App.jsx:558" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"导航"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_674f6488e69701a8096c" data-node-id="nd_674f6488e69701a8096c" data-source="src/App.jsx:561" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"GIS 任务管理平台"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_31b8f563363ec6a1e37d" data-node-id="nd_31b8f563363ec6a1e37d" data-source="src/App.jsx:564" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"登录页"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_b40b52f2e125bbbab124" data-node-id="nd_b40b52f2e125bbbab124" data-source="src/App.jsx:567" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"GIS地图总览"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_acf5654d7798f9f36481" data-node-id="nd_acf5654d7798f9f36481" data-source="src/App.jsx:570" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"设施点位管理"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_52a079566d7379080f63" data-node-id="nd_52a079566d7379080f63" data-source="src/App.jsx:573" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"巡检任务工单"}
            </p>
            <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 block"} data-oid="oid_nd_4369dde26a1e4865465a" data-node-id="nd_4369dde26a1e4865465a" data-source="src/App.jsx:576" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
              {"影像记录"}
            </p>
          </section>
          <section className={"visual-node visual-section flex flex-col items-stretch justify-start flex-nowrap gap-[20px] p-[0px]"} data-oid="oid_nd_d10911ccaa806b7fb5b9" data-node-id="nd_d10911ccaa806b7fb5b9" data-source="src/App.jsx:580" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
            <section className={"visual-node visual-section grid grid-cols-2 gap-[16px] p-[0px]"} data-oid="oid_nd_5bed6e1f5ebccc264842" data-node-id="nd_5bed6e1f5ebccc264842" data-source="src/App.jsx:581" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="section">
              <table className={"visual-node visual-table w-full border-collapse rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[8px] p-[16px]"} data-oid="oid_nd_4d7dd06d15d7849a4bcd" data-node-id="nd_4d7dd06d15d7849a4bcd" data-source="src/App.jsx:582" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="table">
                <tbody>
                {__VIBE_REPEAT_ND_4D7DD06D15D7849A4BCD.map((_, index) => (
                  <tr key={String(index)} className="visual-repeat-item" data-repeat-template="oid_nd_4d7dd06d15d7849a4bcd" data-repeat-index={index}>
                    <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_c3e03ce1485dc676a1a1" data-node-id="nd_c3e03ce1485dc676a1a1" data-source="src/App.jsx:586" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                      {"ImageRecordTable"}
                    </p>
                    <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_eebf8d105f7b953240f5" data-node-id="nd_eebf8d105f7b953240f5" data-source="src/App.jsx:589" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_844cd28b1ae59ec83b1f" data-node-id="nd_844cd28b1ae59ec83b1f" data-source="src/App.jsx:590" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"文件名"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_672217107701921db2cb" data-node-id="nd_672217107701921db2cb" data-source="src/App.jsx:593" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"设施"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_0f4369fb321b1fd5df1a" data-node-id="nd_0f4369fb321b1fd5df1a" data-source="src/App.jsx:596" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"关联工单"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_2367b3b8fca4e4f16795" data-node-id="nd_2367b3b8fca4e4f16795" data-source="src/App.jsx:599" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"上传人"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_be584bceff147f3fd4d4" data-node-id="nd_be584bceff147f3fd4d4" data-source="src/App.jsx:602" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"上传时间"}
                      </p>
                    </div>
                    <div className={"visual-node visual-container rounded-lg border border-slate-200 bg-slate-50 flex flex-row items-center justify-start flex-nowrap gap-[16px] p-[12px_16px]"} data-oid="oid_nd_122f20d6e4a2366dfe39" data-node-id="nd_122f20d6e4a2366dfe39" data-source="src/App.jsx:606" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="container">
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_1c66887a03a0200d45f7" data-node-id="nd_1c66887a03a0200d45f7" data-source="src/App.jsx:607" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"facility_123_20250101.jpg"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_98babad22eaac55a6add" data-node-id="nd_98babad22eaac55a6add" data-source="src/App.jsx:610" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"东区雨水井盖"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_2663186696fb1c72f505" data-node-id="nd_2663186696fb1c72f505" data-source="src/App.jsx:613" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"TASK-20250101-001"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_1ce61e5d0ac57d870905" data-node-id="nd_1ce61e5d0ac57d870905" data-source="src/App.jsx:616" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"李四"}
                      </p>
                      <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] text-sm text-slate-700 flex-1 block"} data-oid="oid_nd_18a33b11db6ef037d9f2" data-node-id="nd_18a33b11db6ef037d9f2" data-source="src/App.jsx:619" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                        {"2025-01-01 10:00"}
                      </p>
                    </div>
                  </tr>
                ))}
                </tbody>
              </table>
              <form className={"visual-node visual-form rounded-xl border bg-white flex flex-col items-stretch justify-start flex-nowrap gap-[12px] p-[20px]"} data-oid="oid_nd_233fa7771cb532cc0afa" data-node-id="nd_233fa7771cb532cc0afa" data-source="src/App.jsx:627" data-source-file="src/App.jsx" data-source-kind="container" data-visual-type="form" onSubmit={(event) => submitVisualForm(event, "int_4aa4d2745025")}>
                <p className={"visual-node visual-text m-0 text-[var(--typography-body)] leading-relaxed text-[var(--color-text)] font-semibold text-slate-900 block"} data-oid="oid_nd_bfa611ecc2ff0c4b98b5" data-node-id="nd_bfa611ecc2ff0c4b98b5" data-source="src/App.jsx:628" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="text">
                  {"ImageUpload"}
                </p>
                <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_f003242c99cdf6a712e7" data-node-id="nd_f003242c99cdf6a712e7" data-source="src/App.jsx:631" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入facility_id"} type="text" placeholder={"请输入facility_id"} name={"facility_id"} />
                <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_ab0534530bcca8feeb48" data-node-id="nd_ab0534530bcca8feeb48" data-source="src/App.jsx:632" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入task_id"} type="text" placeholder={"请输入task_id"} name={"task_id"} />
                <input className={"visual-node visual-input w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2 text-[var(--typography-body)] text-[var(--color-text)] rounded-lg border-slate-300 block"} data-oid="oid_nd_b7d322a910d45be1d57d" data-node-id="nd_b7d322a910d45be1d57d" data-source="src/App.jsx:633" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="input" aria-label={"请输入file"} type="text" placeholder={"请输入file"} name={"file"} />
                <button className={"visual-node visual-button inline-flex items-center justify-center border border-transparent px-4 py-2 text-[var(--typography-body)] font-semibold cursor-pointer rounded-lg bg-blue-600 text-white block"} data-oid="oid_nd_e1d06589967b05404bdc" data-node-id="nd_e1d06589967b05404bdc" data-source="src/App.jsx:634" data-source-file="src/App.jsx" data-source-kind="element" data-visual-type="button">
                  {"提交ImageUpload"}
                </button>
              </form>
            </section>
          </section>
        </div>
      </main>
      <UploadPanel endpoint="/api/v1/inspection-tasks/{task_id}/image-records" params={["task_id"]} label="ImageUpload" />
    </>
  )
}

const VISUAL_PAGES = [
  { id: "pg_84d89db01e10593f3b95", path: "/", title: "GIS 任务管理平台", Component: PageGIS },
  { id: "pg_a5b005395ae6d3043102", path: "/login", title: "登录页", Component: PagePage2 },
  { id: "pg_3ef29fe64b63540aa509", path: "/map", title: "GIS地图总览", Component: PageGIS3 },
  { id: "pg_283dc622ab23467345a1", path: "/facilities", title: "设施点位管理", Component: PagePage4 },
  { id: "pg_eca864dfaf900929291a", path: "/tasks", title: "巡检任务工单", Component: PagePage5 },
  { id: "pg_e589a8e8a38b75ccd70e", path: "/image-records", title: "影像记录", Component: PagePage6 },
];

export default function App() {
  const [activePageId, setActivePageId] = useState(
    VISUAL_PAGES[0]?.id || '',
  );
  const activePage =
    VISUAL_PAGES.find((page) => page.id === activePageId) ||
    VISUAL_PAGES[0];
  if (!activePage) return null;
  const ActivePage = activePage.Component;
  return (
    <>
      <nav className="visual-page-nav">
        {VISUAL_PAGES.map((page) => (
          <button
            key={page.id}
            type="button"
            className={page.id === activePageId ? 'is-active' : ''}
            onClick={() => setActivePageId(page.id)}
          >
            {page.title}
          </button>
        ))}
      </nav>
      <ActivePage onNavigate={setActivePageId} />
    </>
  );
}

// 循环模板样本数据：删除单条时只移除一个数据项。
const __VIBE_REPEAT_ND_27F121BDD30EF2A3885A = [0];
const __VIBE_REPEAT_ND_13824823B52743AD19A5 = [0];
const __VIBE_REPEAT_ND_4D7DD06D15D7849A4BCD = [0];
