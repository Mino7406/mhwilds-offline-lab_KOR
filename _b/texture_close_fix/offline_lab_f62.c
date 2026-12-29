// offline_lab_f62.dll : the kit's one REFramework plugin (reframework\plugins). It holds eleven fixes that know nothing of each other:
//   F62   a loose texture's file is closed twice (crash), see parts/f62/offline_lab_f62.c
//   F100  the draw "not the same as last time" of the new monsters' behaviour tables, see parts/prevrandom/offline_lab_prevrandom.c
//   F103  the least health a monster keeps when only monsters hit it, in the six new quests, see parts/emhealth/offline_lab_emhealth.c
//   F104  the chosen line of the large monster guide stays out of the save, see parts/listindex/offline_lab_listindex.c
//   F105  em0166, em1165, em5010 and em5011 are no master rank monsters, see parts/mrid/offline_lab_mrid.c
//         the map icon of an arch-tempered monster that is no champion has the red frame, see parts/iconframe/offline_lab_iconframe.c
//         107001 cuts the hunter's maximum health like 630007, see parts/hpcut/offline_lab_hpcut.c
//   F86   a loose texture never starts with the open file of somebody else (loading for ever), see parts/filekey/offline_lab_filekey.c
//         the armor by series screen always has its tabs and shows the rank of the pressed one, see parts/armortab/offline_lab_armortab.c
//         104008 follows the rules the game ties to the number 109005, and 109000 to 109005 no longer follow rules of other quests, see parts/heroproof/offline_lab_heroproof.c
//         the canteen chairs of the grand hub can be used, see parts/hubmeal/offline_lab_hubmeal.c
// One file under the old name, because the installers up to 1.2.2 accept no other name in reframework\plugins: a player who goes back to
// an older kit can still install and remove everything.
// The sources are taken as they are. Only the names they share are kept apart here. Build: build.ps1
#define DllMain f62_main
#define reframework_plugin_initialize f62_initialize
#define InitParam f62_param
#define text f62_text
#define g_result f62_result
#define k_old f62_old
#define k_new f62_new
#include "parts/f62/offline_lab_f62.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain draw_main
#define reframework_plugin_initialize draw_initialize
#define InitParam draw_param
#define text draw_text
#define g_result draw_result
#define k_old draw_old
#define k_new draw_new
#include "parts/prevrandom/offline_lab_prevrandom.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain health_main
#define reframework_plugin_initialize health_initialize
#define InitParam health_param
#define text health_text
#define g_result health_result
#define k_old health_old
#define k_new health_new
#include "parts/emhealth/offline_lab_emhealth.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain line_main
#define reframework_plugin_initialize line_initialize
#define InitParam line_param
#define text line_text
#define g_result line_result
#define k_old line_old
#define k_new line_new
#include "parts/listindex/offline_lab_listindex.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain mrid_main
#define reframework_plugin_initialize mrid_initialize
#define InitParam mrid_param
#define text mrid_text
#define g_result mrid_result
#define k_old mrid_old
#define k_new mrid_new
#include "parts/mrid/offline_lab_mrid.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain icon_main
#define reframework_plugin_initialize icon_initialize
#define InitParam icon_param
#define text icon_text
#define g_result icon_result
#define k_old icon_old
#define k_new icon_new
#include "parts/iconframe/offline_lab_iconframe.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain hpcut_main
#define reframework_plugin_initialize hpcut_initialize
#define InitParam hpcut_param
#define text hpcut_text
#define g_result hpcut_result
#define k_old hpcut_old
#define k_new hpcut_new
#include "parts/hpcut/offline_lab_hpcut.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain key_main
#define reframework_plugin_initialize key_initialize
#define InitParam key_param
#define text key_text
#define g_result key_result
#define k_old key_old
#define k_new key_new
#include "parts/filekey/offline_lab_filekey.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain tab_main
#define reframework_plugin_initialize tab_initialize
#define InitParam tab_param
#define text tab_text
#define g_result tab_result
#define k_old tab_old
#define k_new tab_new
#include "parts/armortab/offline_lab_armortab.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain hero_main
#define reframework_plugin_initialize hero_initialize
#define InitParam hero_param
#define text hero_text
#define g_result hero_result
#define k_old hero_old
#define k_new hero_new
#include "parts/heroproof/offline_lab_heroproof.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN
#define DllMain chair_main
#define reframework_plugin_initialize chair_initialize
#define InitParam chair_param
#define text chair_text
#define g_result chair_result
#define k_old chair_old
#define k_new chair_new
#include "parts/hubmeal/offline_lab_hubmeal.c"
#undef DllMain
#undef reframework_plugin_initialize
#undef InitParam
#undef text
#undef g_result
#undef k_old
#undef k_new
#undef BETA_IMAGE_SIZE
#undef FN
#undef FN_SIZE
#undef SITE
#undef SITE_SIZE
#undef H_FN

__declspec(dllexport) unsigned char reframework_plugin_initialize(const f62_param* p) {
    f62_initialize((const f62_param*)p);
    draw_initialize((const draw_param*)p);
    health_initialize((const health_param*)p);
    line_initialize((const line_param*)p);
    mrid_initialize((const mrid_param*)p);
    icon_initialize((const icon_param*)p);
    hpcut_initialize((const hpcut_param*)p);
    key_initialize((const key_param*)p);
    tab_initialize((const tab_param*)p);
    hero_initialize((const hero_param*)p);
    chair_initialize((const chair_param*)p);
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    f62_main(h, why, r);
    draw_main(h, why, r);
    health_main(h, why, r);
    line_main(h, why, r);
    mrid_main(h, why, r);
    icon_main(h, why, r);
    hpcut_main(h, why, r);
    key_main(h, why, r);
    tab_main(h, why, r);
    hero_main(h, why, r);
    chair_main(h, why, r);
    return TRUE;
}
