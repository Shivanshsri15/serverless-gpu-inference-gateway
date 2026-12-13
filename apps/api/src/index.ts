import { LocalFileQueue } from "@sgig/queue";
import { LocalFileJobRepository } from "@sgig/storage";
import { createApp } from "./app";
import { loadConfig } from "./config";

const config = loadConfig();
const jobRepository = new LocalFileJobRepository(config.dataDir);
const queue = new LocalFileQueue(config.dataDir);
const app = createApp({ config, jobRepository, queue });

app.listen(config.port, () => {
  console.log(
    JSON.stringify({
      msg: "API listening",
      port: config.port,
      dataDir: config.dataDir,
    }),
  );
});