import { pendingSetup, savePendingSetup } from "./training/firstRun"
import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router"
import { i18n } from "./i18n"
const HomePage = () => import("./pages/HomePage.vue")
const IntegrationPage = () => import("./pages/IntegrationPage.vue")
const NotFoundPage = () => import("./pages/NotFoundPage.vue")
const TasksPage = () => import("./pages/TasksPage.vue")
const ToolsPage = () => import("./pages/ToolsPage.vue")
const DatasetPage = () => import("./pages/DatasetPage.vue")
const TrainingWorkbenchPage = () => import("./pages/TrainingWorkbenchPage.vue")
const SettingsContainerPage = () => import("./pages/SettingsContainerPage.vue")
const GuidePage = () => import("./pages/GuidePage.vue")
const ParamsPage = () => import("./pages/ParamsPage.vue")
const GenericArtifactDetailPage = () => import("./components/extensions/GenericArtifactDetailPage.vue")
const GenericPluginSettingsPage = () => import("./components/extensions/GenericPluginSettingsPage.vue")

const trainingQuery = (model: string, engine: string, target: string) => ({
  path: "/training",
  query: { model, engine, target },
})

const routes: RouteRecordRaw[] = [
  { path: "/", component: HomePage, meta: { titleKey: "app.brand" } },
  { path: "/training", component: TrainingWorkbenchPage, meta: { titleKey: "training.title" } },
  { path: "/dataset", redirect: "/dataset/manage" },
  { path: "/dataset/manage", component: DatasetPage, props: { tab: "manage" }, meta: { titleKey: "dataset.title" } },
  { path: "/dataset/editor", component: DatasetPage, props: { tab: "editor" }, meta: { titleKey: "dataset.title" } },
  { path: "/dataset/tagger", component: DatasetPage, props: { tab: "tagger" }, meta: { titleKey: "dataset.title" } },
  { path: "/tasks", component: TasksPage, meta: { titleKey: "tasks.title" } },
  { path: "/settings", redirect: "/settings/ui" },
  { path: "/settings/ui", component: SettingsContainerPage, props: { tab: "ui" }, meta: { titleKey: "settings.title" } },
  { path: "/settings/api", component: SettingsContainerPage, props: { tab: "api" }, meta: { titleKey: "settings.title" } },
  { path: "/settings/engines", component: SettingsContainerPage, props: { tab: "engines" }, meta: { titleKey: "settings.title" } },
  { path: "/settings/advanced", component: SettingsContainerPage, props: { tab: "advanced" }, meta: { titleKey: "settings.title" } },
  // Update and changelog now live inside the About tab.
  { path: "/settings/update", redirect: "/settings/about" },
  { path: "/settings/changelog", redirect: "/settings/about#release-notes" },
  { path: "/settings/plugins", redirect: "/settings/advanced" },
  {
    path: "/settings/plugins/:pluginId",
    name: "plugin-settings",
    component: GenericPluginSettingsPage,
    meta: { titleKey: "extensionHost.settings.title" },
  },
  { path: "/settings/about", component: SettingsContainerPage, props: { tab: "about" }, meta: { titleKey: "settings.title" } },
  { path: "/help/guide.html", component: GuidePage, meta: { titleKey: "guide.title" } },
  // 旧 URL → 新 IA redirect
  { path: "/lora/index.html", redirect: "/training" },
  { path: "/lora/basic.html", redirect: () => trainingQuery("sd15", "kohya", "lora") },
  { path: "/lora/master.html", redirect: () => trainingQuery("sdxl", "kohya", "lora") },
  { path: "/lora/sdxl.html", redirect: () => trainingQuery("sdxl", "kohya", "lora") },
  { path: "/lora/flux.html", redirect: () => trainingQuery("flux", "kohya", "lora") },
  { path: "/lora/sd3.html", redirect: () => trainingQuery("anima", "kohya", "lora") },
  { path: "/lora/anima-fast.html", redirect: () => trainingQuery("anima", "anima-fast", "lora") },
  { path: "/lora/kohaku-moss", redirect: () => trainingQuery("moss-image", "kohaku-moss", "lora") },
  { path: "/lora/anima-fast", redirect: () => trainingQuery("anima", "anima-fast", "lora") },
  { path: "/lora/anima-finetune.html", redirect: () => trainingQuery("anima", "kohya", "finetune") },
  { path: "/lora/krea2.html", redirect: () => trainingQuery("krea2", "musubi", "lora") },
  { path: "/lora/krea2", redirect: () => trainingQuery("krea2", "musubi", "lora") },
  { path: "/lora/ideogram4.html", redirect: () => trainingQuery("ideogram4", "musubi", "lora") },
  { path: "/lora/ideogram4", redirect: () => trainingQuery("ideogram4", "musubi", "lora") },
  { path: "/lora/klein", redirect: () => trainingQuery("klein", "ai-toolkit", "lora") },
  { path: "/dreambooth/index.html", redirect: () => trainingQuery("sdxl", "kohya", "finetune") },
  { path: "/tagger.html", redirect: "/dataset/tagger" },
  { path: "/native-tageditor.html", redirect: "/dataset/editor" },
  { path: "/dataset-editor.html", redirect: "/dataset/editor" },
  { path: "/tageditor.html", redirect: "/dataset/editor" },
  { path: "/task.html", redirect: "/tasks" },
  { path: "/other/settings.html", redirect: "/settings/ui" },
  { path: "/other/about.html", redirect: "/settings/about" },
  { path: "/other/changelog.html", redirect: "/settings/changelog" },
  // 未纳入 v1 导航但保留可访问的页面
  {
    path: "/tensorboard.html",
    component: IntegrationPage,
    props: { title: "TensorBoard", src: "/proxy/tensorboard/", configurable: true },
    meta: { title: "TensorBoard" },
  },
  { path: "/lora/tools.html", component: ToolsPage, meta: { titleKey: "tools.title" } },
  { path: "/lora/params.html", component: ParamsPage, meta: { titleKey: "paramsPage.title" } },
  {
    path: "/plugins/:pluginId/artifacts/:artifactId",
    name: "plugin-artifact-detail",
    component: GenericArtifactDetailPage,
    meta: { titleKey: "extensionHost.artifact.title" },
  },
  { path: "/:pathMatch(.*)*", component: NotFoundPage, meta: { titleKey: "notFound.title" } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  async scrollBehavior(to) {
    if (to.path !== "/settings/about" || !["#acknowledgements", "#release-notes"].includes(to.hash)) return { top: 0 }
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
    return { el: to.hash, top: 96 }
  },
})

router.beforeEach(to => {
  if (to.path !== "/training" || to.query.model || to.query.engine) return
  const pending = pendingSetup()
  if (pending) return { path: to.path, query: { ...to.query, ...pending }, hash: to.hash }
})

router.afterEach((route, _from, failure) => {
  if (!failure && route.path === "/training" && route.query.model) savePendingSetup()
  const titleKey = typeof route.meta.titleKey === "string" ? route.meta.titleKey : "app.brand"
  document.title = `${i18n.global.t(titleKey)} | ${i18n.global.t("app.brand")}`
})

export default router
