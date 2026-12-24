import { copyFile } from "node:fs/promises";
for (const name of ["base", "tiny"])
  await copyFile(`../../data/${name}.bin`, `dist/${name}.bin`);
await copyFile("src/model.d.ts", "dist/model.d.ts");
