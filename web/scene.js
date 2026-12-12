import * as THREE from "./vendor/three/three.module.js";
import { GLTFLoader } from "./vendor/three/GLTFLoader.js";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { RoomEnvironment } from "./vendor/three/RoomEnvironment.js";
import { scenarios, selectedPump } from "./scenarios.js";
import { paintSurface } from "./corrosion.js";

const embedded = new URLSearchParams(location.search).has("embed");
document.documentElement.classList.toggle("embedded", embedded);
const stage = document.getElementById("stage");
const status = document.getElementById("scene-status");
const selector = document.getElementById("scenario");
const viewButtons = [...document.querySelectorAll("[data-view]")];
let pump = selectedPump(4);
const views = {
  overview: { camera: [5.0, 3.2, 6.7], target: [0.35, 1.15, 0] },
  body: { camera: [2.4, 1.8, 3.1], target: [0.8, 1.45, 0.35] },
  gauge: { camera: [2.5, 2.4, 1.45], target: [2.5, 2.4, 0.39] },
};

async function createScene() {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.7));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.19;
  renderer.shadowMap.enabled = true;
  stage.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#24363b");
  scene.fog = new THREE.FogExp2("#24363b", 0.058);
  const camera = new THREE.PerspectiveCamera(42, 1, 0.05, 70);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.minDistance = .45;
  controls.maxDistance = 18;
  controls.maxPolarAngle = Math.PI * .48;

  const environment = new RoomEnvironment();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(environment, .04).texture;
  environment.dispose();
  pmrem.dispose();
  scene.add(new THREE.HemisphereLight("#ddf8ff", "#425950", 1.4));
  const key = new THREE.DirectionalLight("#fef3df", 2.7);
  key.position.set(1, 8, 5);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.normalBias = 0.025;
  scene.add(key);
  const rim = new THREE.DirectionalLight("#9ddfc8", 1.9);
  rim.position.set(-4, 3, -5);
  scene.add(rim);

  const material = (color, metalness = .25, roughness = .55) =>
    new THREE.MeshStandardMaterial({ color, metalness, roughness });
  const steel = material("#6e848a", .65, .34);
  const painted = material("#34656a", .5, .42);
  const plinth = material("#344347", .35, .59);
  const support = material("#829782", .35, .53);

  function mesh(geometry, appearance, position, parent = scene) {
    const object = new THREE.Mesh(geometry, appearance);
    object.position.set(...position);
    object.castShadow = true;
    object.receiveShadow = true;
    parent.add(object);
    return object;
  }

  function box(size, position, appearance) {
    return mesh(new THREE.BoxGeometry(...size), appearance, position);
  }

  function tube(points, radius, appearance, parent = scene) {
    const path = new THREE.CatmullRomCurve3(points.map((point) => new THREE.Vector3(...point)));
    return mesh(new THREE.TubeGeometry(path, 40, radius, 16, false), appearance, [0, 0, 0], parent);
  }

  const floor = box([48, .1, 48], [0, -.10, 0], material("#2a3c40", .13, .86));
  floor.castShadow = false;
  const grid = new THREE.GridHelper(40, 40, "#607673", "#405459");
  grid.position.y = -.046;
  scene.add(grid);
  box([4.75, .24, 2.15], [0, .08, 0], plinth);
  box([4.7, .07, 2.10], [0, .225, 0], support);

  const { scene: equipment } = await new GLTFLoader().loadAsync("./assets/water-pump.glb");
  equipment.scale.setScalar(3);
  equipment.position.y = .27;
  equipment.traverse((object) => {
    if (!object.isMesh) return;
    object.castShadow = true;
    object.receiveShadow = true;
  });
  scene.add(equipment);

  tube([[1.7, 1.47, 0], [2.6, 1.47, 0], [3.25, 1.52, 0], [3.58, 2.03, 0], [3.59, 3.0, 0]], .19, painted);
  tube([[.96, 2.55, -.05], [.96, 3.18, -.05], [.96, 3.52, -.65], [.96, 3.52, -2.7]], .138, steel);
  for (const [x, y, z, horizontal] of [[2.28, 1.47, 0, true], [3.59, 2.5, 0, false], [.96, 3, -.05, false]]) {
    const flange = mesh(new THREE.CylinderGeometry(.28, .28, .12, 32), steel, [x, y, z]);
    flange.rotation.z = horizontal ? Math.PI / 2 : 0;
  }

  const gauge = document.createElement("canvas");
  gauge.width = gauge.height = 512;
  const dial = gauge.getContext("2d");
  dial.fillStyle = "#eceee4";
  dial.fillRect(0, 0, 512, 512);
  dial.translate(256, 256);
  dial.font = "23px sans-serif";
  dial.textAlign = "center";
  dial.fillStyle = "#1d2b2b";
  dial.fillText("кПа", 0, 87);
  for (let tick = 0; tick <= 16; tick++) {
    const angle = (135 + tick * 270 / 16) * Math.PI / 180;
    const c = Math.cos(angle), s = Math.sin(angle), major = tick % 4 === 0;
    dial.beginPath();
    dial.moveTo(c * 226, s * 226);
    dial.lineTo(c * (major ? 188 : 207), s * (major ? 188 : 207));
    dial.strokeStyle = "#1d2b2b";
    dial.lineWidth = major ? 5 : 2;
    dial.stroke();
    if (major) dial.fillText((tick / 10).toFixed(1), c * 161, s * 161 + 6);
  }
  const angle = (135 + 270 * 1.14 / 1.6) * Math.PI / 180;
  dial.beginPath();
  dial.moveTo(0, 0);
  dial.lineTo(188 * Math.cos(angle), 188 * Math.sin(angle));
  dial.strokeStyle = "#a9252f";
  dial.lineWidth = 6;
  dial.stroke();
  const dialTexture = new THREE.CanvasTexture(gauge);
  dialTexture.colorSpace = THREE.SRGBColorSpace;
  const dialBody = mesh(new THREE.CylinderGeometry(.26, .26, .07, 48), steel, [2.5, 2.4, .36]);
  dialBody.rotation.x = Math.PI / 2;
  mesh(new THREE.CircleGeometry(.235, 48), new THREE.MeshBasicMaterial({ map: dialTexture }), [2.5, 2.4, .40]);
  tube([[2.5, 1.52, .12], [2.5, 1.88, .16], [2.5, 2.25, .36]], .028, steel);

  // Reference textures visualise the scenarios independently of server inference.
  const textureLoader = new THREE.TextureLoader();
  const surface = document.createElement("canvas");
  surface.width = surface.height = 256;
  paintSurface(surface, { transparent: true });
  const rustTexture = new THREE.CanvasTexture(surface);
  rustTexture.colorSpace = THREE.SRGBColorSpace;
  const rustMaterial = new THREE.MeshStandardMaterial({
    map: rustTexture, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2,
  });
  const rust = new THREE.Group();
  scene.add(rust);
  const rustPatch = mesh(new THREE.PlaneGeometry(.72, .6), rustMaterial, [1.07, 1.39, .665], rust);
  rustPatch.rotation.z = -.22;
  const rustBase = mesh(new THREE.PlaneGeometry(1.05, .48), rustMaterial, [-.48, .275, .60], rust);
  rustBase.rotation.x = -Math.PI / 2;

  const oil = new THREE.Group();
  scene.add(oil);
  const residue = material("#291e12", .4, .13);
  const puddle = mesh(new THREE.SphereGeometry(1, 48, 16), residue, [.21, .29, .89], oil);
  puddle.scale.set(.55, .013, .21);
  const crack = new THREE.Group();
  scene.add(crack);
  tube([[.88, 1.72, .68], [.99, 1.59, .69], [.96, 1.53, .70], [1.06, 1.44, .70], [1.03, 1.36, .69], [1.16, 1.25, .65]], .011, material("#221f20"), crack);
  const defects = { rust, oil, crack };

  const qrTextures = await Promise.all(scenarios.map(async ({ tag }) => {
    const texture = await textureLoader.loadAsync(`./assets/qr-${tag}.png`);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  }));
  box([.55, .55, .038], [-1.17, 1.30, .84], material("#ebf3e7"));
  const qr = mesh(new THREE.PlaneGeometry(.50, .50), new THREE.MeshBasicMaterial(), [-1.17, 1.30, .864]);
  const badge = document.getElementById("stage-tag");
  const qrImage = document.getElementById("qr");
  const summary = document.getElementById("scenario-summary");

  function setPump(value) {
    const scenario = scenarios[value - 1];
    if (!scenario) return;
    pump = value;
    badge.textContent = scenario.tag;
    selector.value = value;
    summary.textContent = scenario.label;
    qrImage.src = `./assets/qr-${scenario.tag}.png`;
    qrImage.alt = `QR насоса ${scenario.tag}`;
    qr.material.map = qrTextures[value - 1];
    qr.material.needsUpdate = true;
    for (const [name, object] of Object.entries(defects)) object.visible = scenario.defects.includes(name);
    stage.dataset.pump = scenario.tag;
  }

  function setView(name) {
    camera.position.set(...views[name].camera);
    controls.target.set(...views[name].target);
    controls.update();
    for (const button of viewButtons) button.setAttribute("aria-pressed", button.dataset.view === name);
  }

  for (const [index, scenario] of scenarios.entries()) {
    selector.add(new Option(`${index + 1} · ${scenario.label}`, index + 1));
  }
  selector.addEventListener("change", () => {
    setPump(Number(selector.value));
    const url = new URL(location.href);
    url.searchParams.set("pump", pump);
    history.replaceState(null, "", url);
  });
  for (const button of viewButtons) button.addEventListener("click", () => setView(button.dataset.view));

  const resize = () => {
    const width = stage.clientWidth, height = stage.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.fov = camera.aspect < 1.45 ? 49 : 42;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  };
  new ResizeObserver(resize).observe(stage);
  setPump(pump);
  setView("overview");
  resize();
  status.hidden = true;
  stage.dataset.ready = "true";
  window.addEventListener("message", (event) => {
    if (embedded && event.origin === location.origin && event.source === parent && event.data?.type === "pumpinspect:scenario") {
      setPump(event.data.pump);
    }
  });
  if (embedded) parent.postMessage({ type: "pumpinspect:ready" }, location.origin);
  renderer.setAnimationLoop(() => {
    controls.update();
    renderer.render(scene, camera);
  });
}

createScene().catch((error) => {
  status.textContent = "3D-сцена недоступна. Проверьте поддержку WebGL в браузере.";
  console.error(error);
});
