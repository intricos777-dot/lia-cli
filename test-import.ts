import { loadConfig, Config } from "./config.js";

const config = loadConfig();
console.log(typeof config, config.dataDir);

const c: Config = config;
console.log(c.model);
