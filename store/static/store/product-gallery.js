async function mountModel(canvas, url) {
  const [THREE, { OrbitControls }, { GLTFLoader }] = await Promise.all([
    import("three"),
    import("three/addons/controls/OrbitControls.js"),
    import("three/addons/loaders/GLTFLoader.js"),
  ]);
  const { scene: model } = await new GLTFLoader().loadAsync(url);
  const bounds = new THREE.Box3().setFromObject(model);
  const { radius, center } = bounds.getBoundingSphere(new THREE.Sphere());
  if (!Number.isFinite(radius) || radius <= 0) {
    throw new Error("The model has no displayable geometry.");
  }

  const group = new THREE.Group();
  group.add(model);
  group.scale.setScalar(1 / radius);
  group.position.copy(center).multiplyScalar(-1 / radius);

  const scene = new THREE.Scene();
  const keyLight = new THREE.DirectionalLight(0xfff1dd, 2.4);
  keyLight.position.set(4, 6, 3);
  scene.add(group, keyLight, new THREE.HemisphereLight(0xffffff, 0xa28c77, 2));

  const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 30);
  camera.position.set(2.5, 1.8, 2.5);

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;

  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.minDistance = 1.35;
  controls.maxDistance = 9;
  controls.addEventListener("change", () => renderer.render(scene, camera));

  const resizeObserver = new ResizeObserver(() => {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    renderer.render(scene, camera);
  });
  resizeObserver.observe(canvas);

  const angles = new THREE.Spherical();
  const rotation = new Map([
    ["ArrowLeft", [-0.15, 0]],
    ["ArrowRight", [0.15, 0]],
    ["ArrowUp", [0, -0.15]],
    ["ArrowDown", [0, 0.15]],
  ]);
  canvas.addEventListener("keydown", (event) => {
    const step = rotation.get(event.key);
    const zoomIn = event.key === "+" || event.key === "=";
    if (!step && !zoomIn && event.key !== "-") return;

    event.preventDefault();
    angles.setFromVector3(camera.position);
    if (step) {
      angles.theta += step[0];
      angles.phi += step[1];
      angles.makeSafe();
    } else {
      angles.radius = THREE.MathUtils.clamp(
        angles.radius * (zoomIn ? 0.86 : 1.16),
        controls.minDistance,
        controls.maxDistance,
      );
    }
    camera.position.setFromSpherical(angles);
    controls.update();
  });
}

const gallery = document.querySelector("[data-product-gallery]");
const imagePanel = gallery.querySelector("[data-image-panel]");
const mainImage = imagePanel.querySelector("img");
const thumbnails = gallery.querySelectorAll("[data-gallery-image]");
const modelPanel = gallery.querySelector("[data-model-panel]");
const modelToggle = gallery.querySelector("[data-model-toggle]");
let selectedThumbnail = thumbnails[0];

function showGalleryPanel(showModel) {
  imagePanel.hidden = showModel;
  if (modelPanel) {
    modelPanel.hidden = !showModel;
    modelToggle.setAttribute("aria-pressed", String(showModel));
  }
  for (const thumbnail of thumbnails) {
    if (thumbnail === selectedThumbnail && !showModel) {
      thumbnail.setAttribute("aria-current", "true");
    } else {
      thumbnail.removeAttribute("aria-current");
    }
  }
}

for (const thumbnail of thumbnails) {
  thumbnail.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (selectedThumbnail !== thumbnail) {
      mainImage.src = thumbnail.href;
      selectedThumbnail = thumbnail;
    }
    showGalleryPanel(false);
  });
}

if (modelToggle) {
  const canvas = modelPanel.querySelector("canvas");
  const status = modelPanel.querySelector("[data-model-status]");
  let modelLoad;

  modelToggle.hidden = false;
  modelToggle.addEventListener("click", async () => {
    const showModel = modelPanel.hidden;
    showGalleryPanel(showModel);
    if (!showModel) return;

    if (!modelLoad) {
      status.textContent = "جارٍ تحميل المعاينة ثلاثية الأبعاد…";
      modelLoad = mountModel(canvas, modelToggle.dataset.modelUrl)
        .then(() => {
          canvas.hidden = false;
          status.hidden = true;
        })
        .catch(() => {
          status.textContent = "تعذّر عرض النموذج ثلاثي الأبعاد.";
          modelLoad = null;
        });
    }
    await modelLoad;
    if (!modelPanel.hidden && !canvas.hidden && document.activeElement === modelToggle) {
      canvas.focus({ preventScroll: true });
    }
  });
}
