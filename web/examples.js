import { paintSurface } from "./corrosion.js";

paintSurface(document.getElementById("sample"));
paintSurface(document.getElementById("mask"), { overlay: true });
