import { index, layout, route, type RouteConfig } from "@react-router/dev/routes";

// Keep route entries in alphabetical order by path to prevent merge collisions across blocks.
export default [
  index("routes/landing.tsx"),
  route("ingresar", "routes/ingresar.tsx"),
  layout("routes/workspace-layout.tsx", [
    route("epm", "routes/epm._index.tsx"),
    route("epm/auditoria", "routes/epm.auditoria.tsx"),
    route("epm/clientes", "routes/epm.clientes.tsx"),
    route("epm/el-nino", "routes/epm.el-nino.tsx"),
    route("hogar/:id", "routes/hogar.$id.tsx"),
  ]),
] satisfies RouteConfig;
