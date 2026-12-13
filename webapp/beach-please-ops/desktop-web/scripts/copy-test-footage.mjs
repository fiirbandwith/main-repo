// Copies the machine-vision crowd test clip into public/ so the Machine Vision
// panel can play it from the same origin (canvas capture needs same-origin video).
// The clip is versioned once, under machine-vision/test_footage; the copy is git-ignored.
// Missing source (e.g. a deploy that only contains desktop-web) is a warning, not an error.
import { copyFileSync, existsSync, mkdirSync, statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = resolve(
  projectRoot,
  "../../../machine-vision/test_footage/WhatsApp Video 2026-12-12 at 17.10.27.mp4"
);
const targetDirectory = resolve(projectRoot, "public/test-footage");
const target = resolve(targetDirectory, "crowd-test.mp4");

if (!existsSync(source)) {
  console.warn(`[copy-test-footage] Test video not found, skipping: ${source}`);
} else if (!existsSync(target) || statSync(target).size !== statSync(source).size) {
  mkdirSync(targetDirectory, { recursive: true });
  copyFileSync(source, target);
  console.log("[copy-test-footage] Copied crowd test video to public/test-footage/crowd-test.mp4");
}
