# Shrink big car GLBs so they are cheap to keep in the repo and fast to load.
#   blender -b -P tools/slim_cars.py -- SRC_DIR OUT_DIR [face_budget] [max_tex]
# Each model: decimated to ~face_budget faces, one joined mesh, textures capped
# at max_tex px, exported as a single .glb with the same name.
import bpy, bmesh, os, sys, glob
from mathutils import Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
BUDGET = int(argv[2]) if len(argv) > 2 else 30000
MAXTEX = int(argv[3]) if len(argv) > 3 else 1024
os.makedirs(OUT, exist_ok=True)

for path in sorted(glob.glob(os.path.join(SRC, "*.glb"))):
    name = os.path.basename(path)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=path)
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH' and len(o.data.polygons)]
        # 1) bake world transforms and join everything first (decimating parts
        #    one by one, or an un-welded mesh, tears the car into shards)
        world = {o.name: o.matrix_world.copy() for o in meshes}
        for o in meshes:
            mw = world[o.name]
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
        keep = set(o.name for o in meshes)
        for o in list(bpy.context.scene.objects):
            if o.name not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        act = meshes[0]
        with bpy.context.temp_override(active_object=act, object=act,
                                       selected_objects=meshes, selected_editable_objects=meshes):
            bpy.ops.object.join()
        # 2) weld coincident vertices (UVs live on loops, so they survive)
        me = act.data
        total = sum(len(p.vertices) - 2 for p in me.polygons)
        bm = bmesh.new(); bm.from_mesh(me)
        diag = max((max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts)) for i in range(3))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=diag * 1e-5)
        bm.to_mesh(me); bm.free(); me.update()
        # 3) gentle decimation of the single welded mesh, only if still over budget
        tris = sum(len(p.vertices) - 2 for p in me.polygons)
        if tris > BUDGET:
            mod = act.modifiers.new("lod", 'DECIMATE')
            mod.ratio = BUDGET / float(tris)
            mod.use_collapse_triangulate = True
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            new_me = bpy.data.meshes.new_from_object(act.evaluated_get(dg))
            act.modifiers.remove(mod)
            act.data = new_me
            me = new_me
        for img in bpy.data.images:
            w, h = img.size
            if max(w, h) > MAXTEX:
                k = MAXTEX / float(max(w, h))
                img.scale(max(1, int(w * k)), max(1, int(h * k)))
        bpy.ops.object.select_all(action='DESELECT'); act.select_set(True)
        bpy.context.view_layer.objects.active = act
        outp = os.path.join(OUT, name)
        bpy.ops.export_scene.gltf(filepath=outp, export_format='GLB', use_selection=True,
                                  export_image_format='AUTO', export_jpeg_quality=78, export_apply=False)
        print("SLIM {} {} -> {} faces, {:.1f} MB -> {:.1f} MB".format(
            name, total, len(act.data.polygons), os.path.getsize(path) / 1e6, os.path.getsize(outp) / 1e6), flush=True)
    except Exception as e:
        print("SLIM FAIL", name, e, flush=True)
