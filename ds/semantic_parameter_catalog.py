"""R7 audited numeric schema fingerprints; reviewed by stable method and parameter.

A changed or unregistered definition cannot inherit a semantic assertion.
"""

NUMERIC_POLICY = {
    'atl-01-0d5b8076f24c': {
        'gap_pct': ('35d7a20504f233aa98ea694f3165afadbeb60a047f02d69a166cbad0c5563cce', 'depth_geometry', 'internal_exact'),
    },
    'atl-01-39129af7e1ef': {
        'magnification': ('3a9d1685b2beff80a22c684ceb533fc948fdcda7331ea9e3383f82bf52838ba3', 'camera_optics', 'internal_exact'),
    },
    'atl-01-3ebfb6c88887': {
        'focal_mm': ('7d6d828a132851d0c47b7e8a6ff6ab41a208ca7652d728074c11f703e3229d3c', 'camera_optics', 'internal_exact'),
        'distance_m': ('a357e2619f7186fa23601fffab1a634821cdcb0dfa852167526a0cb84a67ffb1', 'camera_optics', 'internal_exact'),
    },
    'atl-01-61d1e85d673f': {
        'focal_mm': ('103a225b487f14907f5139cce935e6e96a157f3aa3890fe5984e5d1fbef8e41f', 'camera_optics', 'internal_exact'),
        'camera_distance_m': ('96fa3d1eefc5116642b0d544bc68d7a39876aa7162217a158ef6a9fd4b436d8d', 'camera_optics', 'internal_exact'),
    },
    'atl-01-94cae6be74d2': {
        'focal_mm': ('4df9e6477a23f5e2202a7bf16ee22f31a62df98cf8e046f3d47882cf118f6400', 'camera_optics', 'internal_exact'),
    },
    'atl-01-a65b9b9ba4c2': {
        'shift_pct': ('6ba6e480b1ce4ef282aa1008202420a6dae8927dba224965e68cd492b7522400', 'camera_geometry', 'internal_exact'),
        'roof_margin_pct': ('fabe4e06c04a068b3ca1ca13f98412bf34efe4fc609faaef4ab9b12b744e3c61', 'camera_geometry', 'internal_exact'),
    },
    'atl-01-de52e9d01f4b': {
        'focal_mm': ('eb9a7f326b6a8e63a65bb6f51e8e17f00ed1e79a68a2495e2dbef8f590dc2001', 'camera_optics', 'internal_exact'),
    },
    'atl-01-f2704a9ceb23': {
        'focal_mm': ('d28d4f8dcd6ccae4f0eac855ca5e53d7c045ace1fab132c09c2e3184db662f9e', 'camera_optics', 'internal_exact'),
        'near_distance_cm': ('8ed50618ab6d23240f00b58930176eb3d5ccfbc40a99788f02a11c3608526135', 'camera_optics', 'internal_exact'),
    },
    'atl-02-30a5ac89867c': {
        'edge_context_pct': ('c03ff5054a898aeb6a1f5859a4f92fbab22045906566a52802c3de1d9ab89af0', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-393d5390015d': {
        'stitch_tilt_deg': ('bf623c17dbb2390330e939b1a57bce1ed8b86d4d1c2b625068f5647eedbed434', 'crop_and_scale', 'internal_exact'),
        'stitch_offset_pct': ('0fb8d7b346d36e736f7a314165ce9ca45f6b47a020e0444975d25edc0c36cd8d', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-3daa593fc128': {
        'headroom_pct': ('bd03a3fd6208e1988977b1242955d79f85c5d8145418e8cd0b58b3f29717b67e', 'crop_and_scale', 'internal_exact'),
        'ground_margin_pct': ('7fc13debbd1c3152074021ea101ef31eea474163ca5370f9eeb0ed8213604345', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-48403ac293d7': {
        'side_margin_pct': ('e5995f3347cbbcb6d9a795c553a9e4b64ee2df0cece58d29c8242e2a8ca59688', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-6c8fdaea6bfd': {
        'subject_height_pct': ('bc55dc19fde516c83131ee6c39601965c05ac78e92eb24999c2cfd57a476798d', 'crop_and_scale', 'internal_exact'),
        'horizon_pct': ('5f4a647c3134c337178a98c5dea6e4e78787abf8eef8ad7d1f0bd995fe1c88c6', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-8f6244c27d1a': {
        'lead_margin_pct': ('6f4afbbd6922a0806b65a6886ecd90f0435334887bdccf026ce438dd54187935', 'crop_and_scale', 'internal_exact'),
        'back_margin_pct': ('cb3e6b841e4df492ee878b33f208018f7a1159d8cc3ab96292453e61e8e47b7c', 'crop_and_scale', 'internal_exact'),
    },
    'atl-02-d75a4d2a92ee': {
        'gaze_room_pct': ('55deac17cd68f7f25fa428187987ccec14cd0fe59225275384c4fad4274d9d5e', 'crop_and_scale', 'internal_exact'),
    },
    'atl-03-0ed64c1f4d1f': {
        'camera_height_cm': ('e2d07515d87ec1038ec098a786c501edf6e2dfe0f86c7dfe31847452c34063a0', 'camera_geometry', 'internal_exact'),
        'tilt_up_deg': ('b8767a518a65505c13945551c1340f47023952802050e60c46cf0e5cd1b8c573', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-2797b6b61a18': {
        'down_tilt_deg': ('acfdd8788cd0e7612d131de888d7f1192a1263219583b616c2adf64661d1c9c7', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-2dffbd3d1a96': {
        'roll_deg': ('18ba6b70e26ba01d7e5de217633ff02b3f23cdd0463a313026a9299b69b84585', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-608b10a61e06': {
        'yaw_deg': ('006e31011d0f8a8230f3a516b45991db4e15d8403f3161002a07d1b63b236d6a', 'camera_geometry', 'internal_exact'),
        'profile_room_pct': ('457e9b639898af1f6e165f73ca45915fea4671ee0e2af5d61ac180a51ab39d14', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-8690c920810d': {
        'opening_pct': ('49b67ad0980e6fd79881369759d4fc0c0c50524e8fa9db12973d12c552ffb789', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-948d90b1b3b0': {
        'roll_deg': ('77827cc9ef727fdfbb522728151aac21b35a0cf651d68b8ebbb658deac957665', 'camera_geometry', 'internal_exact'),
        'subject_spacing_pct': ('d2e7dfdd866d53e0581a84f0a8b0969057427ffe24dda45475786bd1149791e2', 'camera_geometry', 'internal_exact'),
    },
    'atl-03-e12a8d997102': {
        'eye_offset_cm': ('3bb2ae5a4e1116859a0c1a5f4b823342ea19ea321c8c405862c9151c6156b09b', 'camera_geometry', 'internal_exact'),
    },
    'atl-04-25b87dc425d3': {
        'narrowest_gap_pct': ('46d832ac2a9f8a78264516993e7d0194d9e0c324887c2d046c70105fa05ee42f', 'composition_geometry', 'internal_exact'),
    },
    'atl-04-3a64a5e9f41e': {
        'repeat_count': ('0d2e37c66cd625a9da2a17e97078eea81aec4020374be330849316a0e3c900ac', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-04-61232d8de576': {
        'empty_share_pct': ('df0b69651b68a8df0153a80685317eb505e2e807658c8287ed8c7c4aaa032777', 'composition_geometry', 'internal_exact'),
    },
    'atl-04-75612c4f7aa2': {
        'cross_height_pct': ('bef0628cbd2dfa1578883e73dfa258d6056674265d3840a42567d0309ab446b6', 'composition_geometry', 'internal_exact'),
    },
    'atl-04-cf9e3946d821': {
        'gaze_room_pct': ('1dbf66e4f3e4afb8d97083d5c6898624f728678f7e90184ae0dc19123d732055', 'composition_geometry', 'internal_exact'),
    },
    'atl-04-f67358ac8452': {
        'frame_weight_pct': ('fc9bf53dbad04c7234f6bd2922516874582149ee0fd40e12d253269fedffdfb5', 'composition_geometry', 'internal_exact'),
        'head_gap_pct': ('704eefed3f9df02a7cd11836b46969fad0c1d7e7ea0502cf3b85f779d216fb2e', 'composition_geometry', 'internal_exact'),
    },
    'atl-05-1d520a8d7878': {
        'elevation_deg': ('7b143e6331a69e8dff9241fa66c0d03b15bf5d142ffb9182dbc18a023d8bfef1', 'lighting', 'qualified_term'),
        'nose_shadow_pct': ('9ee6f6e0f9e72d3188be19a008cda5dd7ca0fe1be550d192ddafc5cd84256e4c', 'lighting', 'qualified_term'),
        'fill_drop_ev': ('290d8279b9722bb7815ef1617586877a62a1cdcb19ef953b3ed7fadbce7aab48', 'lighting', 'qualified_term'),
    },
    'atl-05-4d25c7c404fb': {
        'below_subject_cm': ('a3a6857460168db1117595cc8d17e3ee3c6790355950c2d363bb216b3f8fa602', 'lighting', 'qualified_term'),
    },
    'atl-05-64180b8145da': {
        'height_deg': ('327bb53788e504414172966eed5d8e179ac13f1bdde96cf7ea3bbe0bf1d15135', 'lighting', 'qualified_term'),
        'source_span_deg': ('b0b8781353f3b93d302477d70283176387a776408d6759c639bcb1fc408add86', 'lighting', 'qualified_term'),
        'off_axis_deg': ('cb299bb1ba282e2752b95743b400e384653add40d2733d129c9341b6117a9622', 'lighting', 'qualified_term'),
    },
    'atl-05-6abebc6447ca': {
        'azimuth_deg': ('a5f3337bb1aee4530b5f3f18c92e6c8c0ed47d6b693405279f0b573cfcd14814', 'lighting', 'qualified_term'),
        'shadow_drop_ev': ('e29e76af09a565f6b624a7e58f23eefd23d311a6d77893e26ac9fe93df68e882', 'lighting', 'qualified_term'),
    },
    'atl-05-8da5252e6c84': {
        'back_angle_deg': ('f3ee44dd11699c295e10c5829da95ec2f5890309db1b0f6c91c0a3687df5fd4e', 'lighting', 'qualified_term'),
        'front_fill_ev': ('86873aea54d225c0ecb57425f0a829f889863956325bb1cb976a7b9ce0775eb3', 'lighting', 'qualified_term'),
    },
    'atl-05-8ef63f2feb17': {
        'source_span_deg': ('98c412468b040cec8fe5b5b75bf5395e2aca12baee01e82597c73ae144a6ce0c', 'lighting', 'qualified_term'),
        'length_ratio': ('30db39a822c812dd7dc60200bbccd771c21f7d8b94b7d16bc6686ad172ab22fa', 'lighting', 'qualified_term'),
    },
    'atl-05-c808a8a8d8cf': {
        'azimuth_deg': ('a18b38f11bc43cbca83513447a83f1f35fcff3a9818a71a256694df1cd35fcfa', 'lighting', 'qualified_term'),
        'elevation_deg': ('70ab1e3d8217bc2cb52fe69fba71b41d8718725b85135d17d7def163bb5b2efe', 'lighting', 'qualified_term'),
        'triangle_pct': ('2065189b1cc26d8aee933d9cca7287097fb5cd1066d83d9d57722a9fea902ea5', 'lighting', 'qualified_term'),
    },
    'atl-05-e732d82bc90e': {
        'panel_distance_cm': ('b958c3ee5ee772490ba083859885060844de5ca3fd788a86447a189bddb0779d', 'lighting', 'qualified_term'),
        'panel_width_cm': ('a379d9e8afad76bc8b4b553bdb872673ba28c75247e6461e32e61a82c1c76ca5', 'lighting', 'qualified_term'),
        'target_drop_ev': ('cacda82b98b9bee1c3cf3a7fcebec78d41a157fed9b1f858131e6c0714749bb6', 'lighting', 'qualified_term'),
    },
    'atl-05-e7e9ee49d08d': {
        'background_delta_ev': ('b44d662adafdd64aa0ada5a6c6707da0ec04e49a8f0ee1f7f9a71afd829f6f88', 'lighting', 'qualified_term'),
    },
    'atl-06-13c4de06fe02': {
        'dark_pct': ('d7dfe907095ce7e993a4940a4d831a97aed2742409ea991447cde71fd5ee8ee2', 'palette', 'qualified_term'),
        'mid_pct': ('dfd7f678913b05ad3f8f3d0accde1c85f721fc3e0d99bd9dbc139e0c580605ed', 'palette', 'qualified_term'),
        'light_pct': ('9e1409a202612588ac6cc8991f99e33b30e3621c4cc6b28b75deb0d8d1082654', 'palette', 'qualified_term'),
    },
    'atl-06-1ad1ee76b0d0': {
        'center_hue_deg': ('e40904d4c21b10207173ff2907c7207aab03599752750212ed2469151b251434', 'palette', 'minimal_numeric_fallback'),
        'half_span_deg': ('bac25f668938dad2dc6e90ed9a97e9839e58ee38beb51546fb1a8a6d8d894e66', 'palette', 'minimal_numeric_fallback'),
        'dominant_pct': ('03bfa1459f62f713e1508ada2745e574f64eab7aa7387292a88bc789be497b52', 'palette', 'minimal_numeric_fallback'),
    },
    'atl-06-5f3b9a77454d': {
        'warm_pct': ('9626d437d80e27cb3ddf61a983d1cc809e62621a1a0edc1c6de4ce6d39c10551', 'palette', 'qualified_term'),
    },
    'atl-06-8da9c16389c7': {
        'patch_area_pct': ('e2318bded315ba22b1e8707f5b3fbf9cc034ad51b0e42e0732a1d374b872a9c4', 'palette', 'qualified_term'),
    },
    'atl-06-ae49eeb600de': {
        'accent_area_pct': ('75f187b84f2865bf1f23e2bd0dc366209217343525c06ce04f30db9435f0d759', 'palette', 'qualified_term'),
    },
    'atl-06-b5a77a947e00': {
        'black_pct': ('40c2a0d98ff8376dc49c3b4eee1a8d2950579993c3d51f37bcf10fb9be7421f0', 'palette', 'qualified_term'),
        'subject_pct': ('4e4103e475ec0f681f233eb798697803b076699d625afb7dafa34aeb5ea9e012', 'palette', 'qualified_term'),
        'white_pct': ('33d3c052dfd19cd82230218bed77b8ff5370b31f9376d1321403ceae0295e149', 'palette', 'qualified_term'),
    },
    'atl-06-c3ca280ef77e': {
        'base_hue_deg': ('f198199ec496ae1ed1d86e3eccf556dcee605b31ce120b50845bca37a3d0cbbf', 'palette', 'minimal_numeric_fallback'),
        'split_deg': ('463926463295ab7233a71e5cbf23816d3d1ced257f3d476d7a28c800dc53dbfc', 'palette', 'minimal_numeric_fallback'),
        'base_area_pct': ('9ed1ffe68108171a5a191a6d2ec49963fbe9ce448f18dcbc2e2edc51f65a640d', 'palette', 'minimal_numeric_fallback'),
    },
    'atl-06-d3ccce0b5d3d': {
        'scene_sat_limit_pct': ('1b3516b4ef1bebb319eca630e333878b692d42e6ed0777d45b291e84deca2e15', 'palette', 'qualified_term'),
        'accent_area_pct': ('d47d6b198d59b27b986a5b44c5a475cc00c28c5fa94024b7f9f21b64954e0ba4', 'palette', 'qualified_term'),
    },
    'atl-06-df1482dc1c65': {
        'warm_kelvin': ('b8d8ba290ced720e742dea4033de39630d19b6d175f8c91fccec0943fcf9d8d4', 'palette', 'minimal_numeric_fallback'),
        'cool_kelvin': ('038f5504a0769056e1f2a3bc084c80158e65b527f586e4f1461efef71cbda565', 'palette', 'minimal_numeric_fallback'),
        'spill_pct': ('216209c380716282cca0ce8632524856781740e985ec71a1460390ccec9cd4ed', 'palette', 'minimal_numeric_fallback'),
    },
    'atl-07-118e4d7e0c71': {
        'edge_width_mm': ('edcc52637513787f985ee3fa5e4a208940cc8f9a2d566ff2311b5171931f7691', 'material_rendering', 'qualified_term'),
    },
    'atl-07-2d8e9bd44287': {
        'thickness_mm': ('a23a8410dff3fd07fcd9387ce2655d397cd8bae19c08a01b87ad9be3edaee9cc', 'material_rendering', 'qualified_term'),
    },
    'atl-07-414ec40d6fac': {
        'groove_depth_mm': ('344dd8a6c6d51b68ec718020ee63d140cc801883712a76da84ac48096aec0d3d', 'texture_rendering', 'qualified_term'),
    },
    'atl-07-51d9431de0bc': {
        'layer_count': ('10eca216eb2211ce3d10b3dacdc4f714850b0faffc485661101b2c07942c4394', 'exact_cardinality', 'verbal_exact_count'),
        'one_layer_transmission_pct': ('e76cd4c438bc010bf76e3fcbc590cd5f52d021b4637513cf0bbceef8c7b8cde8', 'material_rendering', 'qualified_term'),
        'stagger_cm': ('7edcbaa00158cf0d7ff544f3a57b820e2f74e683c57e4aeae4a8b7d25c7394a6', 'material_rendering', 'qualified_term'),
    },
    'atl-07-6f80759c986f': {
        'light_incidence_deg': ('1a32fc2db46ffb94cdfc7d0b3997ae2cfe48f48395f8e1f91d8623762ec20d22', 'material_rendering', 'qualified_term'),
    },
    'atl-07-7b1087dae1ae': {
        'pile_mm': ('f7946649d167fccb9f158896824a236fe511d30b0ab5d6b8a11618e8320ee3a5', 'texture_rendering', 'qualified_term'),
        'knit_pitch_mm': ('9583c43d1545596afd4457fc66f89c55ffa590dcd3d230654d27a51136477c1b', 'texture_rendering', 'qualified_term'),
    },
    'atl-07-8573f1f98cd8': {
        'wet_area_pct': ('d91e8c1b76139f7d5b378669a55d2aad44c6bc5826d3d23009337d37e6050271', 'material_rendering', 'qualified_term'),
    },
    'atl-07-9d12a5440831': {
        'groove_spacing_mm': ('a424508df456bb94c70231da059818d779ca367b8fe61a847f04907c58cc8a65', 'texture_rendering', 'minimal_numeric_fallback'),
        'reflection_width_pct': ('2da6621b360bcfb08f8b65ecd7fbe0a806cef1ae0a2ec670a2c497808d4e2e9a', 'texture_rendering', 'minimal_numeric_fallback'),
    },
    'atl-07-c35e294eeba2': {
        'light_stripe_pct': ('65718879cc9aff8f443f9a9b7127d63465722f4da7d7e69d1141ca4c77c27a07', 'material_rendering', 'minimal_numeric_fallback'),
        'dark_stripe_pct': ('bff9f6d2f6491e16210bf469b8077b1663f705dea6dcb4fb8b3452a833e45f53', 'material_rendering', 'minimal_numeric_fallback'),
    },
    'atl-08-1d1538608b21': {
        'near_size_pct': ('bb592dc6d70309948bbd82e7c33246715157905dd37d7cbbde58c32bd81faad6', 'depth_geometry', 'internal_exact'),
        'far_scale_pct': ('0b7e35586063e93bd9d790afc90866aa3480aa1bfe82dbb4802dc2c4727920f5', 'depth_geometry', 'internal_exact'),
    },
    'atl-08-25fe6988b218': {
        'far_pct': ('be2b2cddc2b664026de65fdf5fb9bfdb515b86bbe5acf1601cfcd3a85580b5d3', 'depth_geometry', 'internal_exact'),
        'stages': ('5d97589b52c01bd8c7dca53235e7e1e1239ab6c424e5b9f4b1f96dd817b64d36', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-08-a77e44f28db0': {
        'foreground_pct': ('1d4a1bb46a38f3c5ea8a00f115530dcca0858d3e2e7c01ba6cb28ddbe6ac55bf', 'tonal_grading', 'minimal_numeric_fallback'),
        'subject_pct': ('e55f88c87b217b846afd863c18bfd94fa3caca211731dcf900f6f52e56fc431e', 'tonal_grading', 'minimal_numeric_fallback'),
        'background_pct': ('4fc95715c96f099295815b7d7b1747fb9b6164e31edc7320db5591b18cc283d0', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'atl-08-accf11f5775d': {
        'start_distance_m': ('01986f91da8fddf1d2a03629d7ca78a508cca0d0e425c203d876150f9af62bd5', 'camera_optics', 'internal_exact'),
        'far_distance_m': ('dc5da1704e1e0afcc4bc3f96a2bde1640ed990ad10dd8c58637a7f1e4ffd7124', 'camera_optics', 'internal_exact'),
        'far_contrast_pct': ('f8e014b6e43bab555d4d91de34da8e80297a3fedd8be7e812c0d5bea39a717ba', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'atl-08-af21624133c6': {
        'overlap_pct': ('25c86ebc641ba1b9bc77e63fdc4ee534d6f6ed9ad72344ec9884a86cf6eb0509', 'occlusion', 'internal_exact'),
    },
    'atl-08-b2bc0027c07e': {
        'near_travel_pct': ('28abf7ca1992e7d67e89ecc9fbbaa44e27daa08ef69343abbcd0a49bff8990f8', 'motion_timing', 'minimal_numeric_fallback'),
        'far_travel_pct': ('79030605e614e9a086e5a2806313ecf727dfb698f5c42fd97a7ed2787a0589b7', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-08-b9848fbb764d': {
        'near_area_pct': ('3f3275d5c0cad31ada70573959795a562eb1bc9a37b56cf6bd9eb7882922e056', 'depth_geometry', 'internal_exact'),
    },
    'atl-08-c4b660dbe054': {
        'spread_cm': ('a14ceeae8a14d973f3a0d5abe96ee209b449dd338743136ba14cdf0a7475e307', 'depth_geometry', 'internal_exact'),
        'penumbra_cm': ('96d967991ba9ed0c51e9d8901b2feb0395c83f421ac75291e39ffe324f1469ad', 'depth_geometry', 'internal_exact'),
    },
    'atl-09-0f28f84a423f': {
        'aperture': ('51c2008363610c3119355ecd090c2d148f526b7076d3bff97e97d8b618f36252', 'camera_optics', 'internal_exact'),
        'near': ('e73ab4bc8010706701830aadb77ef39d537c9af324417bca70fa554ea0708db3', 'camera_optics', 'internal_exact'),
        'far': ('a3cd9789709d80bb8b6bff751a27f8d9815822fd1e666e9ee41e444aaa9884c0', 'camera_optics', 'internal_exact'),
    },
    'atl-09-4ee3bb0b0f70': {
        'spread': ('02d69a974e65436e3f731a7e5b28c773feaf20b8294d182d78c9ffefc2196310', 'camera_optics', 'internal_exact'),
    },
    'atl-09-8184bf822c9c': {
        'tilt': ('56e79a232a56ed4653fab12317d34b5228bf8327f8b1864ba2dd52403aae440a', 'camera_optics', 'internal_exact'),
    },
    'atl-09-c0cf259a2251': {
        'aperture': ('aaf20cbbaf393ca0a8fd339d1cce9021ea60f895e1d9d6a430fb4b4f016d64f0', 'camera_optics', 'internal_exact'),
        'gap': ('a27821a517de3c401061f0386c384b119cbf17b881c7608dd70ff5b8a6fa740d', 'camera_optics', 'internal_exact'),
    },
    'atl-09-dbcba200bb1b': {
        'aperture': ('738faafc18948a840948400f729d87be3958f104e0bdef9da8dd4f8d055aa445', 'camera_optics', 'internal_exact'),
    },
    'atl-09-f059c89a909a': {
        'strength': ('0ad1be04eeb317fe84d4c8e0b546cac71242ba2c333af314a407f2da25054129', 'camera_optics', 'internal_exact'),
    },
    'atl-09-f7da3ca3119d': {
        'frames': ('fa76d05e2df5b345ed34badf8630f5bf9c936bd291218c902f7688172d44b82b', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-10-3282b86b994b': {
        'shutter': ('1fdd6132771c48fc9891b4d5b328319e6ed3aeda907e529f7717e86307426875', 'motion_timing', 'qualified_term'),
    },
    'atl-10-3d74d23ceef5': {
        'shutter': ('b45c62bc3ddbf46aafcbbb1463e46e1fd8abfdb5d8e31f43f1fdfe55c60aff0a', 'motion_timing', 'qualified_term'),
        'roll': ('4a2698e084c869fc47653ef4450fc7fca1557fc9d1c216a12a07140c0fbdc313', 'motion_timing', 'qualified_term'),
    },
    'atl-10-41f985967b2d': {
        'shutter': ('ac1b1769be63c4e7dac313af4c18faa920325752f5b7709ee91f772018a91399', 'motion_timing', 'qualified_term'),
    },
    'atl-10-8f93374b2b40': {
        'shutter': ('10632581651df5c1a1487dd244c9a273eabb239054e6eef8d0a8c9001edfa189', 'motion_timing', 'qualified_term'),
    },
    'atl-10-9da784553e1d': {
        'speed': ('a593640f1f7c8a6551a55dcf37aea07b21d50ae432fb3c24c4778c129c56c273', 'motion_timing', 'qualified_term'),
    },
    'atl-10-9e6897e37d8e': {
        'shutter': ('f893203b8a25b15866e789e570e8f5838f095fe265e42d8a35075f7db5b07ade', 'motion_timing', 'minimal_numeric_fallback'),
        'short': ('7d6fd9bde4019826e060106532b1d5c57fa7b4a1532bddc8856c6955953fdf9d', 'motion_timing', 'minimal_numeric_fallback'),
        'long': ('1d1e0a7a3766b35b38b0587c7b618e62dd59a42cde5439f77a3e5526801a419c', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-10-9ffa86958298': {
        'count': ('28648d72e5d46e0d23ae1af306935e95f52c13210840c5f72cdb91a661f7643d', 'exact_cardinality', 'verbal_exact_count'),
        'gap': ('1fab5e6db38489c9c4f9f19256cabaa1e402622f34db219e9727c39716b340d7', 'motion_timing', 'qualified_term'),
    },
    'atl-10-ba97a56853b5': {
        'shutter': ('4d34eef9cd8780a828f76ab960945b1ef634b9637e1e5a57e82615cb4f1e6985', 'motion_timing', 'qualified_term'),
    },
    'atl-10-fea310b59005': {
        'speed': ('777859dbd7f530c64b6098c5f241d418f5492aab3984bf82371dcde6cd96a03d', 'motion_timing', 'qualified_term'),
    },
    'atl-11-2ddbce49d54a': {
        'share': ('4d68ed54b2486cf7ab0d0f17200f34a6d60e1b9ebdb940c6e4ff91cab71f5180', 'composition_geometry', 'internal_exact'),
    },
    'atl-12-420949270924': {
        'scale': ('6eaa95158b808ded66689caf29d691fe218e3c7620e73d98b456ce2015b1bb1f', 'medium_construction', 'minimal_numeric_fallback'),
    },
    'atl-12-530be39d5c9f': {
        'bands': ('d956b7455c96fc5f4265f154ce310165bf90013158058f8c838b92e8d55e8405', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-12-6d7f279b9e10': {
        'plates': ('40826ce400ca16432877b652366ec868b93a020e85fa08d0ae55c4b720f811fc', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-12-c6524110a0f6': {
        'white': ('74855d73e64294723cee32dd72bbd7d8cb58c1b2d546e467473b286e25580733', 'medium_construction', 'minimal_numeric_fallback'),
    },
    'atl-12-caa084833483': {
        'layers': ('312df64c352930548e483af3ee7fee42af7bfc05229f90109ca2e137f2f8a4a5', 'exact_cardinality', 'verbal_exact_count'),
        'spacing': ('bfc5eac20c89604d27e7b2319086a2148fe7eae30e0f5c9904803a0a32bb7361', 'medium_construction', 'minimal_numeric_fallback'),
    },
    'atl-12-e8784076f458': {
        'layers': ('57261a38f642f6c612064c0a1fe7cd4a23a235aa875b16bf19a21db10edb4e56', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-13-057d2a623c9e': {
        'streak': ('11d45b1ad8818d0c31fe44d146fa32410e8cdf6f69f8964ffd8719acea7fbbf1', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-0682a44c0bc4': {
        'degrees': ('685ba1c41454f4908487041bbac9d8af823481333ed27f130d9b6c4d5189a6d7', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-2a95a0038c36': {
        'degrees': ('17d286a97b48f3f8896261f864ae7000caebb227949b79c9d74ede1454135589', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-3069fbf8e741': {
        'gap': ('ff05d1296c43387acaa434aeac08711b476a75bf9ea29dd61789ea9f6eb4f4aa', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-482a1b570a28': {
        'travel': ('9305db090e2f766c8c39101eed93f21c30ce2425418debfacfe72546e520035d', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-53d307892124': {
        'start': ('9e5fbdbe33f6f3fc4a1d2ab34675881e99d8d29d8b7815eb0f84573a729df6ff', 'motion_timing', 'minimal_numeric_fallback'),
        'end': ('d625e254701e13a95be10354175a1f72ae111e7ce6d3504b957d644571719b3d', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-62841a4b3ff8': {
        'share': ('267f779265608bb82072f051561b21bdf69ad21d508db19f55280e15dca00920', 'motion_timing', 'minimal_numeric_fallback'),
        'travel': ('6e7caf4c421c3ad3f741761a25fef5b51d93434df895ef60a26906b5728884e9', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-b88b3a190b39': {
        'degrees': ('1d561b7f29a6c8138c50ba3ad1e48fc6479d27d78e844a98a8d734fee03da191', 'motion_timing', 'minimal_numeric_fallback'),
        'radius': ('97cdb3618ddf9612e1690f17e0348fc63cd896570c79dce91feb7c6cfed22c6e', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-bd4091831155': {
        'distance': ('570beb6b78d4d9ff5882ff1569bad241d4da89de942c6ef2662afb8a61336479', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-e0ff6ac57af5': {
        'distance': ('cea2eb910b22f99d314065119959f6e590a6fa5b56e201ee01d2f02cb1c5b898', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-e5dab95f5cb4': {
        'degrees': ('95a8cbf7b4b00540fdb6da6acd05cf04ac594e80c85c25cb7637fbea6ff1ef52', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-13-ea3c55730077': {
        'travel': ('447da83640849b4dacf7ec62f0e290b6318718a24d3b6449011596ca40d41ee4', 'motion_timing', 'minimal_numeric_fallback'),
    },
    'atl-14-096e73f3b19e': {
        'space': ('fcbb767f2ab2965cda5429f46a7e5d3a684969493db1ce573586bb2b2c62dfc7', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-4018e701c2ae': {
        'side': ('018c72e98b9f78c34a9d0b5a4c24931f0e95e549d33c9b085bf9c4773fa19dcf', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-672c559e0646': {
        'amount': ('253d4019052a5901816fc12294836a2297bb2af61811d0d5e281ddc82ff20825', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-6ed9a3ae4175': {
        'separation': ('d31af25172b5922404d989b8082ae5f9f38c7721a68d2a5fbd8c6ef0cc367950', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-95d3f899058f': {
        'gap': ('3504174aa49dc5c1bb90fb7c755572732e47c27aa6c8943344432e92cc222c32', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-aa82bdba44ab': {
        'scale': ('e7deaef4ed5d3d4714e249ed1f1717512543c5f4c23bbd38400d9eba64c51978', 'crop_and_scale', 'internal_exact'),
    },
    'atl-14-ede147f78ab1': {
        'margin': ('637c3cd4730ae066a3ae100d9318e2c3631c4ce8a802bda3093108e552950261', 'crop_and_scale', 'internal_exact'),
    },
    'atl-15-51dd05a9d11a': {
        'angle': ('9ed759544bee901ccca0375c49cd450de0ef458437256cbf637a1eb2fc0705b4', 'pose_action', 'qualified_term'),
    },
    'atl-15-8f455264550e': {
        'lower': ('9dace5739c33be2167b2161af18693ecf698a3d18f1e84a383e22276191737e8', 'pose_action', 'qualified_term'),
    },
    'atl-15-cb4cb8001760': {
        'load': ('a2848740e219f7c7090db88e7a75383f68481d46f6f29db89c3b56f1c5c9eb61', 'pose_action', 'qualified_term'),
        'twist': ('c020203243df51822cd279ebcfe4cdf32b8c66adc3a3bddc61a85100f523e75d', 'pose_action', 'qualified_term'),
    },
    'atl-16-732fbe8d8483': {
        'lean': ('5b1f4f58e0a2d6302649c2043e913d36780b1fe213d84d496c1d8b64444f72d9', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-16-d954318203f8': {
        'share': ('20a97a56876fd7d2495ea941143da0063a1bc667917c2500c9fd6e448a60136f', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-17-314529bdb61a': {
        'stage_shift': ('170d29646e9eaf37c2ac23ea4028b1e5882a4c3b9225ec8925289c2076e45117', 'expression_timing', 'qualified_term'),
    },
    'atl-17-593af56a534d': {
        'head_yaw': ('150b6d81fa5b5a6905c0b015298b161e9e1f5c0fcef7b2b25b9bfc31d585d718', 'gaze_geometry', 'qualified_term'),
        'eye_yaw': ('e8b53589c2d8337f6c835a308dafbec0574f0e455be862953cc456b5c57af996', 'gaze_geometry', 'qualified_term'),
    },
    'atl-17-e21e03f2006b': {
        'residue': ('a37cecc0595bff545154858404dd2c97e6d565d307f505efc67a39a772c6271d', 'expression_timing', 'qualified_term'),
    },
    'atl-18-0dda153bbe0c': {
        'flexion': ('1e45b8005f592c131318c69e6e08833a7deee8ea521ce9ee98ac4b88867d161e', 'wardrobe_physics', 'minimal_numeric_fallback'),
        'folds': ('b7249edfcdf6908a1596b7f950d86123adfc95854ad6243a9d5ec76c7c109ef4', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-18-2d76ccb74786': {
        'fan_angle': ('eb18637fac9a83a7fe07387f64a5b917ce413f16c0781822c54dad0318bb5a06', 'wardrobe_physics', 'minimal_numeric_fallback'),
        'ridge_count': ('127627781b4f284d6b89f545c2b7aec40a419bbf53a1c83651b057ee043cc91a', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-18-e263a552f7a8': {
        'outer_swing': ('1566590180d1f1eeab10c0ef0a8e6ab8139dfdbdb8414ab9c016233969835069', 'wardrobe_physics', 'minimal_numeric_fallback'),
        'inner_swing': ('a02b18be3d1681ab23d1abb0646e7a550707b0895f424a8bfd4af08234fe92f3', 'wardrobe_physics', 'minimal_numeric_fallback'),
    },
    'atl-19-71052e5e9766': {
        'scale': ('85480addf3941f8a93d8c1ca0cda7b19f867189809851d8c659023637299258c', 'continuity', 'minimal_numeric_fallback'),
        'rotation': ('c251b0bf2b69ea0b15cc427ecc32adde29f870406bc65d2323b137b4ebe9eeac', 'continuity', 'minimal_numeric_fallback'),
    },
    'atl-19-c77a69885b49': {
        'next_offset': ('46457bd6a3467c29b3ec4df5df91dcfe684128ddee11686290f3fa8471a141ec', 'continuity', 'minimal_numeric_fallback'),
    },
    'atl-20-06bff2374ae9': {
        'strength': ('80c65194ed0d320ae41b655dfb3c85b4ce7620a71dfdfa0c78dd816b2a78637f', 'post_processing', 'qualified_term'),
    },
    'atl-20-0d8dc5c6e0fb': {
        'highlight_ev': ('a27c13441d031e538d00ec40c5f1ab912a1c80288d5f1389050bd98d33e83aaf', 'post_processing', 'qualified_term'),
        'shadow_ev': ('7fd9a734ffa26abed9bbec45902c797b38a7c3b00ab62c748f1e65cd187d8ad4', 'post_processing', 'qualified_term'),
        'feather': ('67fabccbc122bb936d6b9bb5518d6f41a297fa0026245ab231275a1df7a3435e', 'post_processing', 'qualified_term'),
    },
    'atl-20-9a2668c6bb56': {
        'lift_ev': ('98e8731ff3bb30aa5437227b00744f69ef2fc6b5902736492321bb640044c644', 'post_processing', 'qualified_term'),
        'shade_ev': ('3298dc7d549bf2a70f7ce6bf073618ac2533d2d8b3623b0eaf7bf004bf997ef7', 'post_processing', 'qualified_term'),
        'feather': ('37f23d600f60eeec94479b96410279ae23227d8374a9ffa248407593ec0689ea', 'post_processing', 'qualified_term'),
    },
    'atl-21-03525b87cb96': {
        'torso_pitch_deg': ('7ffe6c373270d71c4682e6cffe5b86b1fe4c4dee5e4a0d504bbce68206028ce1', 'pose_action', 'qualified_term'),
    },
    'atl-21-160fed5e154c': {
        'offset_cm': ('0522b3e3dfee0c802c20ec443a2f640ec2af86b2649ba80f74ad13cd52f89118', 'pose_action', 'qualified_term'),
    },
    'atl-21-58979dc4894d': {
        'spacing_cm': ('61e6723e2af8e2554aa099a597b0f1489c741a228fb3d44ee58b6c9c0942a6ed', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-21-65080a47f582': {
        'seat_offset_cm': ('595de66d94042922bb4ee53eb14d9159fc4ee917c4bba2ec15d953d86268bcde', 'pose_action', 'qualified_term'),
    },
    'atl-21-73345405b770': {
        'tilt_deg': ('998ed23d8775baa388a85a1bfd4be8ee5c98603463f0a16c1002faa030eee859', 'pose_action', 'minimal_numeric_fallback'),
    },
    'atl-21-7c38139f1f50': {
        'rise_cm': ('3834ff4cd53fbd63bbb0db17a0f372aab9820b793487509b0e5d3cfb62e0e459', 'pose_action', 'qualified_term'),
    },
    'atl-21-7d6f14ef8165': {
        'palm_offset_cm': ('d8f702105737947e49d2c5a8800f33757d73a40493b9ae21747e5dd8db5ce55d', 'pose_action', 'qualified_term'),
    },
    'atl-21-8de79184800f': {
        'spacing_cm': ('5746396fce501a3c9d8be89e3ee97b0b6f358543d12cc969bd8089b034006b05', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-21-9a557ffcabd1': {
        'gap_cm': ('e4ad1547be27aa549a1d9edb85f067587d8d264adb1519f9f4e7878b0f6d588b', 'pose_action', 'minimal_numeric_fallback'),
    },
    'atl-21-ad5e11d6c7f6': {
        'foot_height_cm': ('b92b63ccd527f2dadeb3f93df9a9cd92de2d8b9c46e9cac83c6ed15e29c8b9f4', 'pose_action', 'qualified_term'),
    },
    'atl-21-b7afd2c1027a': {
        'gap_cm': ('86ca0954dd8e2d1cf271811eed4e48c292bb862841af52dc39ac0e6c165c7c7e', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-21-be590d06ab53': {
        'height_cm': ('01591a86b7e09c2f2c73cde26266ad11c3dcbfa1789e7428c0f532d290222e52', 'pose_action', 'minimal_numeric_fallback'),
    },
    'atl-21-dbad5d0b5d73': {
        'angle_deg': ('0f4a8108fa91908c29f966e37d19306ba39a3995d88642ac1b8a6636450c48ce', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-21-ed273f18e9e6': {
        'foot_span_cm': ('643b24a412528b1aac49c1609df1a293ad08d4ea619b6bad8a506791f293cf81', 'pose_action', 'qualified_term'),
    },
    'atl-21-efafee3c58cf': {
        'angle_deg': ('1463fb57f74e4af706e75f240c6a6d24a317e2239c44368f634e4f9e2560bbbe', 'pose_action', 'qualified_term'),
    },
    'atl-21-fdc84044a883': {
        'spacing_cm': ('9de5790f3f4ba7e2fe4c19fe4c5c52c393f988a4a60200c8a7d7fc5276bbd7e6', 'contact_and_interaction', 'minimal_numeric_fallback'),
    },
    'atl-22-881298fef213': {
        'yaw': ('8c4145ab77da69f7a82dde4eecb940eb22517a67086fd3a72d4e4120fe0c035c', 'gaze_geometry', 'minimal_numeric_fallback'),
    },
    'atl-22-cfdfb51d6cf8': {
        'offset': ('76f11aaa397cc36ba9531136620fd8f7ebb5e1a14e63afba157fe48b43fde4cc', 'gaze_geometry', 'minimal_numeric_fallback'),
    },
    'atl-22-e1c493bd8462': {
        'pitch': ('b8b5dd3aac1efe592d4025affd28da03c3cb6420bf57910db73c37cf9164d8b2', 'gaze_geometry', 'minimal_numeric_fallback'),
    },
    'atl-23-016f51a93c4f': {
        'count': ('373eaf7f4aa65c6e20f0dec863b2d0bbc282ea354fb9b008251981652b2a6100', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-23-2ba12f4fb9de': {
        'x': ('c1d4e3e4359a20e2ba7c2d1fc5fcc292ca7ee8a3c67473eb3f9fc7af9b89c2ef', 'camera_geometry', 'internal_exact'),
        'angle': ('696cb6f2f6e356c57499e8559b4a57b2b425f5e0d8d8d8eed01a4979b846aada', 'camera_geometry', 'internal_exact'),
    },
    'atl-23-363a12c4af1e': {
        'open_deg': ('02b257b13d7fd890239515cfff044f60015de1a31c65b64bc29e4520d48c58d5', 'composition_geometry', 'internal_exact'),
    },
    'atl-23-480264341fbf': {
        'clear': ('9dd8e8438efcb3f6bc71d52cbaae0a4e47fbc9c6af4a6cdd2e09841b8fda9366', 'occlusion', 'internal_exact'),
    },
    'atl-23-53d502a2f9cf': {
        'travel': ('6448db7cfdbebb65d38b9fef4226fef69d578706df08c53890310ab72eaadf75', 'camera_geometry', 'internal_exact'),
    },
    'atl-23-725c9f8d4f6d': {
        'size': ('2007231996b62a047bf5566d84ddaee62eb336eaca8b22b3205c9c6d1c5d7ad1', 'composition_geometry', 'internal_exact'),
    },
    'atl-23-7356777b3f13': {
        'gap': ('5356d2beb5c403f87ad28a47d3a0419c8a4e3ee72bf3cbf9c5cbb8b4454650ef', 'camera_geometry', 'internal_exact'),
    },
    'atl-23-805cfd83f42f': {
        'reduce_ev': ('0990aac59959dadf26a6e66d6c60364d3c0714f38e077ec5f4b532d19daf9d1c', 'lighting', 'qualified_term'),
    },
    'atl-23-834fc89fa42a': {
        'near_h': ('f7dc8868b10e20b3929bc300e29b34945610ce6d83680c15979b4ca675b03b86', 'depth_geometry', 'internal_exact'),
        'far_h': ('df00017c27f6d36a226f2d39753d1416df96ffbd826263bc34a10f0d471112cd', 'depth_geometry', 'internal_exact'),
    },
    'atl-23-8939d38db69b': {
        'distance': ('2612182d7731d423fd6709916b45ce15b06e9490c022540f497a7a4a8a086db5', 'occlusion', 'internal_exact'),
        'gap': ('b6c398719f6e4f94322841f73fb2b5d711794ca1d6e5064c1a6148aa0afa6780', 'occlusion', 'internal_exact'),
    },
    'atl-23-91f6eddee494': {
        'open_deg': ('7c1a6742f40c7bb81ed67ba08d6787ae3c5dd7529b4fb57d1b6e3249b053679d', 'composition_geometry', 'internal_exact'),
    },
    'atl-23-bd2984899eaa': {
        'gap': ('733a48e0a155bfecd9682c30a610b42845914db12d0505caeecade0b0c66b54e', 'composition_geometry', 'internal_exact'),
    },
    'atl-23-da7828fef074': {
        'pitch': ('5297e03e2e5c895ddffcde1864ab733c015b16eb9558baf3afc1ac5458e5df5a', 'camera_geometry', 'internal_exact'),
    },
    'atl-23-dbc28b3b5012': {
        'width': ('138f34dd70b2e39d650d710101e4914a7dd575f58724eb52609ebfe142f34937', 'composition_geometry', 'internal_exact'),
    },
    'atl-23-f01769fca063': {
        'vp_x': ('7c7d45b22ef0564829009a98bdcb03aabf278c281d79eabe8e9b06bc9af2b016', 'camera_geometry', 'internal_exact'),
        'height': ('3e830e8fda0ee6d2b8f20d14126e7dba72709ec3c1ee761ba6d776bccd13c5c3', 'camera_geometry', 'internal_exact'),
    },
    'atl-24-051b7a6a645b': {
        'fill': ('67ae5c317e8dfffaafc61731b9cc60f9920e4b4b193b97fc2e115268667ddf59', 'material_rendering', 'minimal_numeric_fallback'),
        'rim_transition': ('9cb8ebd898cb1a57e361112340ba037e7e2856fa263f96fc73c271d91b924d6c', 'material_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-0e8a971be573': {
        'part_length': ('dba3ac1dfc3e131f4641beebebdf1b7306bfa7b1f7d5963a2efdcd2efbd0b492', 'hair_geometry', 'minimal_numeric_fallback'),
        'root_lift': ('6088cae8e52b75705d0118acd90b253e1c5660cf12d96d300492d9b085e870b0', 'hair_geometry', 'minimal_numeric_fallback'),
    },
    'atl-24-1d85180e31bf': {
        'qty': ('f70838435c580296a7c9dfa6f59978386eafd87d1a369046e9d28743bea8b96f', 'exact_cardinality', 'verbal_exact_count'),
        'stitch_step': ('053fa2a04f1b4f0b09f49b8403a7e78b688c077d2fcb4a0d3b80c1a5f6246ac6', 'wardrobe_physics', 'minimal_numeric_fallback'),
    },
    'atl-24-274d1da7e5da': {
        'groups': ('43b69a8deb7af1d6a17d1c9ca9e95b9eb4259654a8eddc970400ed2ae5a7720f', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-24-309f36bb94ac': {
        'strength': ('a97511bf470c03f195026bd9493346d126f165f19cd1dce9a6202edc8d5c04c0', 'palette', 'minimal_numeric_fallback'),
    },
    'atl-24-3319bf85b68e': {
        'length_ratio': ('84fd2a8a2f6e33b3e64b2b116dac22b04969ccb6ef323fb9b050fb94287daaf3', 'anatomy', 'minimal_numeric_fallback'),
        'jaw_ratio': ('4b6053f1e6d715ec715b541f5643610a1f2359084bf7a00986969b5de91d6289', 'anatomy', 'minimal_numeric_fallback'),
    },
    'atl-24-41addcea8244': {
        'footprint': ('cbbef596c81ba88b1c37563ae8d6366ab95ba3219678dc6b4d9b4a74d7052308', 'lighting', 'qualified_term'),
        'secondary': ('8ddc4c2e47f505dc222ae9e74c18e7d8ce1d543f775321c056c790b89db58f0b', 'lighting', 'verbal_exact_count'),
    },
    'atl-24-44b13d7a0dfe': {
        'pitch': ('7415a641c6a0e6a79f56bbb299f24366056ec1126433453addb4feca41446cca', 'texture_rendering', 'minimal_numeric_fallback'),
        'contrast': ('08b22d460a422e3f92d6a7333dffbd8e8536f8ca694c6addafe95fabb821277b', 'texture_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-45661931616b': {
        'separation': ('466f9a55e17cc1286877f2873f34ab6506750e1e170ebbd936dc27fa0abcc52c', 'lighting', 'qualified_term'),
    },
    'atl-24-5a88504fcf0e': {
        'seam_drop': ('23a79d125c14125857b5bcd31497ec31cb20e1c3b6ecd81b4de49767b3449cda', 'wardrobe_physics', 'minimal_numeric_fallback'),
        'sleeve_ease': ('538fa8df8f5c80acb036854265baf52e4c77fe7cb52fad8b0d719642c08e1c99', 'wardrobe_physics', 'minimal_numeric_fallback'),
    },
    'atl-24-6198e19ed75a': {
        'body_rough': ('bb6cefe4d133eb1945de3da5ccae108026c80fd6b41e49ac7980b0a873a14692', 'material_rendering', 'minimal_numeric_fallback'),
        'glaze_rough': ('9c22f86d9440112a5ad42bf39282aeb927b427a6df125ac5d7fea289b10aaa71', 'material_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-6d090877b7a4': {
        'visibility': ('aaf43503d0debd1f931065b9831e04e985a801ad802d32cee2dfa45598456e25', 'scene_intent', 'minimal_numeric_fallback'),
    },
    'atl-24-6d657b9fd8e7': {
        'coverage': ('3a55a976f81d2d665f890405445bcb949ba4372ce0e2ebe5e9e1d3e6084bee91', 'texture_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-706361bd629b': {
        'cap': ('d19d59d4b56bc754244ded94ce4bd27ec28183352cae7537674c22d448defb14', 'art_direction_bounds', 'internal_exact'),
    },
    'atl-24-834333d32ac5': {
        'lift': ('a28fd7e502e704b0805810968535eab57af0bd049e15f034fbe9666173a4c867', 'lighting', 'qualified_term'),
    },
    'atl-24-84682a0fed48': {
        'feather': ('11b61ef114342aa351f700e5e43ee9ca37681ef2ec4522f5fc228744ab73a8dc', 'post_processing', 'minimal_numeric_fallback'),
    },
    'atl-24-8f220c93b8fb': {
        'feature_size': ('34c00582e922e86f9ccae77ba814516adba03b9c913a3b1f9fd463b7017fd897', 'post_processing', 'minimal_numeric_fallback'),
        'gain': ('ef4cc40ae4c49ab303564d0cf8706c0b2903b03ef32d257d315b7a88233f4752', 'post_processing', 'minimal_numeric_fallback'),
    },
    'atl-24-a71b18d2fe14': {
        'inner_visible': ('6808b1bea8b275463601ff2c96eee29be7eb8ab51318800a4c40d1ad5e372be6', 'wardrobe_physics', 'minimal_numeric_fallback'),
    },
    'atl-24-c33c975d4565': {
        'group_limit': ('502010aa9546c9b9086bba2a053e6b4112325f184535c43c15d9c80e71f09cbe', 'art_direction_bounds', 'internal_exact'),
    },
    'atl-24-c3831e358467': {
        'spread': ('1da2914149f3204bf39d73eda7e5abd87042e186536154dec238f7ba0cbbf35f', 'skin_rendering', 'minimal_numeric_fallback'),
        'contrast': ('99aba20e3756de9fcd69ab8dd4385d9f6e4fef5fb0a5d2286ac23712973a4039', 'skin_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-cd2c94e41883': {
        'contact_softness': ('fd0b5129b27f35698a9f66181c3efc9f04417784a6026b495c24fc437ee13775', 'lighting', 'qualified_term'),
        'distant_softness': ('95a7d4018b587e999adcf4914c0b661941e822742a2d48dbae92f476da26f9b7', 'lighting', 'qualified_term'),
    },
    'atl-24-d0bef49cc6ef': {
        'chip_count': ('09491287f9147db82555e4d221f19d6d1498f61db49295b3425bbc6a1fecca75', 'exact_cardinality', 'verbal_exact_count'),
        'chip_span': ('42951c67e6cac7af2b8baee6de557da2b4d29a649092e3076cd4f0af394ca6e8', 'material_rendering', 'minimal_numeric_fallback'),
    },
    'atl-24-dab254db67bd': {
        'main_width': ('2732c3644c12d9bd2495357a695403d6879eb36dad80141802f96ee9dc4cba49', 'medium_construction', 'minimal_numeric_fallback'),
        'detail_width': ('d947ecab47fa10caa453cd905be3a86063ca0c34800a651044c1fdfc0ca582ed', 'medium_construction', 'minimal_numeric_fallback'),
    },
    'atl-24-dd819b932427': {
        'tilt': ('edd9a4c80d105b63238dcd2867ac5bbbf807eaf0bffece64f900f80dce2f4694', 'anatomy', 'minimal_numeric_fallback'),
        'gap': ('3de58291d07dd85a15b2b0ee46da83f90651d60cceafb1dbb568cde0d94ee8bc', 'anatomy', 'minimal_numeric_fallback'),
    },
    'atl-24-e3908a1497a2': {
        'height': ('969410320ed807d75a9e51d6d890a58a7d79c518a05d736a220a3f0d1d86a017', 'hair_geometry', 'minimal_numeric_fallback'),
        'wisps': ('9152bc53d15b350a77690c92a39f1f9e511885159e5f89b2997c8d7f96c58b9e', 'exact_cardinality', 'verbal_exact_count'),
    },
    'atl-24-e97e71424cbc': {
        'dark_max': ('9cc244c0d9330f0e08b89fb82db0112888e9503c0ef40f099dd54b1b10265be8', 'palette', 'minimal_numeric_fallback'),
        'bright_min': ('ecf356ab5c4ff5fbd0ce6bf15a00c1dcad0ac87ab574fbd1509ed4ac059a8b94', 'palette', 'minimal_numeric_fallback'),
    },
    'atl-24-ec4e0db28034': {
        'onset': ('3baa08d6a8c4a6f6d1f82bc69ea874eb26e6fe9efd949cbdf3adbc8c92d75107', 'hair_geometry', 'minimal_numeric_fallback'),
        'wave_length': ('7f3002fed409126ea1f11e6a150cb10df0e6c08cedde8ea9f64091f6e4bc3312', 'hair_geometry', 'minimal_numeric_fallback'),
    },
    'atl-25-12643494021f': {
        'aperture': ('8e29cf8b714f2ffc80d17b4051ba03f66e2a8435dd355b5552a22155df720992', 'camera_optics', 'internal_exact'),
    },
    'atl-25-451ce77f723b': {
        'aperture': ('0e383c40b16c9f399fcb5525f42e150a8332384f9299dca0025a665e74cceb3d', 'camera_optics', 'internal_exact'),
    },
    'atl-26-b5f933f20b6c': {
        'distance_m': ('af73ef1eed482d8c85ba85a8305d0dfa954e231934535e20a1cc14deaaa86ef9', 'camera_optics', 'internal_exact'),
    },
    'atl-26-c872150db716': {
        'distance_m': ('eb8cfc0fbc8c46b74069e7b72007046d3f0b801586d5c135c374f6851e611a90', 'camera_optics', 'internal_exact'),
    },
    'ds-aesthetic-black-white-points': {
        'mid_pct': ('0ca0c2679a19f308841dd129118e895f9e29561bcb4de46c174cc740b4eb3781', 'tonal_grading', 'qualified_term'),
    },
    'ds-aesthetic-colour-treatment': {
        'strength_pct': ('1b99d245ec7c7ad4b0add56ada6b5fbd8f09581451f92e146efe47e784d9ecbe', 'tonal_grading', 'qualified_term'),
    },
    'ds-aesthetic-tonal-scale': {
        'shadow_detail': ('1fd382f897a91eff366c39dfe7188d8ac0ecba9daf7295cc2735219beffad691', 'tonal_grading', 'qualified_term'),
    },
    'ds-camera-look-canon-neutral': {
        'contrast': ('ac9c976c57b9a60cb8842e414938e826159a58c57d72ed09c4f52afd8e63d41d', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('d4cfcccffd7d4b41c165097b9799fc196d726f3222e7450f9dc49e4ed2690a18', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('2e133c816002b7f12fd354ae47d647fa8f2353a25b49ebb71abc4d2ce6f6df15', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('c724f9221a16de99d40866d2160e81c6230fd5f5970a34f2abed34d0dc4648ee', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('38f1302514006a9cd21c40b2fa3078f51a4fee11d7ca7dbc31293d5f834538eb', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-canon-portrait': {
        'contrast': ('ac9c976c57b9a60cb8842e414938e826159a58c57d72ed09c4f52afd8e63d41d', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('7b9a4f27f3d4a8f4931404bb63857c809ec81298467a39e7549a113887282612', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('2e133c816002b7f12fd354ae47d647fa8f2353a25b49ebb71abc4d2ce6f6df15', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('252393e1f985ffdb4e0e7cb2574033bd78c31660aa1bc1b069dadd4f525e0674', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('9b8e9c1180d3b99cf3d5d75bfa6061c0e75a149cecff9e9cc1be181a2ff284a2', 'tonal_grading', 'minimal_numeric_fallback'),
        'skin_detail': ('711f007ace9de452caf4476c765dfc23e3b9ac12a56e08e0d1da61035196bc86', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-neutral-baseline': {
        'contrast': ('db838d5255f5a74b25bd7d7cdde03042aef4cfb50d395048ba409280619b3dfd', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('7b9a4f27f3d4a8f4931404bb63857c809ec81298467a39e7549a113887282612', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('cc03334de7661cca3b50e1a89b8e4d107679c95eb55aae5fe443c0756f2c4fb9', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('c724f9221a16de99d40866d2160e81c6230fd5f5970a34f2abed34d0dc4648ee', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('38f1302514006a9cd21c40b2fa3078f51a4fee11d7ca7dbc31293d5f834538eb', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-nikon-flat': {
        'contrast': ('38efaa7c364fe7159556da1b7a25ba399123d2e2164512288ba9572c1af80d5e', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('d4cfcccffd7d4b41c165097b9799fc196d726f3222e7450f9dc49e4ed2690a18', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('599f66f33bef700e0db9b26aaad0dbae2a3d42818088be74cd443199b64103b4', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('0b9d2131f4756e883ec740965e061b1d29e625544d899fb2877ca95d6bbdb44a', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('38f1302514006a9cd21c40b2fa3078f51a4fee11d7ca7dbc31293d5f834538eb', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-nikon-portrait': {
        'contrast': ('db838d5255f5a74b25bd7d7cdde03042aef4cfb50d395048ba409280619b3dfd', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('7b9a4f27f3d4a8f4931404bb63857c809ec81298467a39e7549a113887282612', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('2e133c816002b7f12fd354ae47d647fa8f2353a25b49ebb71abc4d2ce6f6df15', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('252393e1f985ffdb4e0e7cb2574033bd78c31660aa1bc1b069dadd4f525e0674', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('38f1302514006a9cd21c40b2fa3078f51a4fee11d7ca7dbc31293d5f834538eb', 'tonal_grading', 'minimal_numeric_fallback'),
        'skin_detail': ('6cdb4d42f1899719c1b9bbf6dfe61b6862c033c14c762c296163462b49f2f134', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-pentax-bright': {
        'contrast': ('8ce6a8922a30bfec298410abc01d017c2c3cbaedf52514dbfdebeda979348a82', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('b3eb6cab58a4847312dbc824562be3a92ddde8a682ffe9219c0c36d61c5cc48f', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('cdef693fcbf7a7feadc8057e800706c3de135dcf380f71bbe68ca867e43bf359', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('cc03334de7661cca3b50e1a89b8e4d107679c95eb55aae5fe443c0756f2c4fb9', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('c724f9221a16de99d40866d2160e81c6230fd5f5970a34f2abed34d0dc4648ee', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('e2767bee58c48cfbbde647fab1f35ea2cbb8a326bfd01d5d8eb58e0b2254bd23', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-camera-look-pentax-muted': {
        'contrast': ('ac9c976c57b9a60cb8842e414938e826159a58c57d72ed09c4f52afd8e63d41d', 'tonal_grading', 'minimal_numeric_fallback'),
        'midtone': ('82ba3d0c038f6ad96d3490507fa41790344ae773d1529e08569241f977142138', 'tonal_grading', 'minimal_numeric_fallback'),
        'saturation': ('bb3e28a0d17ccbf9bb59cccbbeb02997565670b47603b282cb74237707d480a7', 'tonal_grading', 'minimal_numeric_fallback'),
        'highlight': ('2e133c816002b7f12fd354ae47d647fa8f2353a25b49ebb71abc4d2ce6f6df15', 'tonal_grading', 'minimal_numeric_fallback'),
        'shadow': ('252393e1f985ffdb4e0e7cb2574033bd78c31660aa1bc1b069dadd4f525e0674', 'tonal_grading', 'minimal_numeric_fallback'),
        'sharpness': ('9b8e9c1180d3b99cf3d5d75bfa6061c0e75a149cecff9e9cc1be181a2ff284a2', 'tonal_grading', 'minimal_numeric_fallback'),
    },
    'ds-impact-cold-warm-collision': {
        'warm_pct': ('a762c84e691d6ac6adce30ec140844a7f8fb70c13b292728eda825b1223fa5e5', 'palette', 'qualified_term'),
    },
    'ds-impact-epic-ensemble': {
        'groups': ('aa4bb493758ec4265eb4b15f436aec0e13b659575aa2d4131dcfdc9421f87283', 'exact_cardinality', 'verbal_exact_count'),
    },
    'ds-impact-low-angle-colossus': {
        'giant_share': ('2638f4fcd951a38ac581060bc3e570c6ee0778067b00bc720587eb5778b47ab5', 'composition_geometry', 'internal_exact'),
        'reference_share': ('c9dd1a9578bb80e22885fd4c6e2c2c75d4d661cbb84c28ed4f43f545270c8bd8', 'composition_geometry', 'internal_exact'),
    },
    'ds-impact-one-anomaly': {
        'normal_pct': ('a11fc7abc9e3341ecbe2e63efe118a4a5b69b3e70bf867b887d051edb6c9d271', 'scene_intent', 'qualified_term'),
    },
    'ds-impact-silhouette-scale': {
        'subject_pct': ('0a2fa0b5f96a1f989b4a53496a19c9e727592f574d59983be22dddb0a8284f17', 'crop_and_scale', 'internal_exact'),
    },
    'ds-impact-single-source-chamber': {
        'lit_pct': ('9a4868954ac0839d31b15c351e23133b15ea994b95d09584ffd1fdb9b892b8db', 'lighting', 'qualified_term'),
    },
    'ds-impact-volumetric-cathedral': {
        'density_pct': ('1e10b894719760238446619e3a564e8382b1a83a49592003b59dbbcf56594488', 'atmosphere', 'qualified_term'),
    },
    'ds-impact-wide-close-distortion': {
        'distance_cm': ('d4ae8f55e785aae0a49d57723d04d32ace69b29b2380c3470d7149ee0e5b74f4', 'camera_optics', 'internal_exact'),
    },
    'ds-post-film-edge-leak': {
        'width_pct': ('aee4bce156e7613610d55c91412f07c948586c7405737b74dc23a8807b74b545', 'post_processing', 'qualified_term'),
    },
    'ds-post-local-colour-mist': {
        'veil_pct': ('d7a1889f04b540f8660084f8fb6626940ecdcc77b29537271a1683088a13ccb1', 'post_processing', 'qualified_term'),
    },
    'ds-post-retro-edge-falloff': {
        'band_pct': ('a0664b984052ed5677fca50281f6a02204b4ecbfce1ef9e0e2b557ae15de5a85', 'post_processing', 'qualified_term'),
    },
    'ds-singleframe-circular-horizon': {
        'height_pct': ('803b982795e4bb42642340a8ffb65e01c8ca25ba19bf6bb5feb59989ea430f12', 'crop_and_scale', 'internal_exact'),
    },
    'ds-singleframe-edge-counterweight': {
        'margin_pct': ('15d5e91d24cc64eedd10560b8f2b8664d2f585818c488257d07e131906124453', 'crop_and_edge', 'internal_exact'),
    },
    'ds-singleframe-narrow-light-band': {
        'band_pct': ('570563fe036ed5eb0140e9383afb36db027e6703e8633da96af5410df783bd00', 'visual_priority', 'internal_exact'),
    },
    'ds-singleframe-near-far-juxtaposition': {
        'near_width_pct': ('a74218ed91495505cb19a943889f192eb1847ac4ce055f7531301fb1b37e56c3', 'composition_geometry', 'internal_exact'),
    },
    'ds-singleframe-paired-negative-space': {
        'gap_pct': ('57daf5ac61b2a36515b3237a4636bfb006b96c28dd27a4d692cc02c9ce9ea869', 'spatial_density', 'internal_exact'),
    },
    'ds-singleframe-warm-island': {
        'share_pct': ('96da491ba6d308a3e2112bc9854ca99bce1672a156041d46442576b0a2b4c5fa', 'palette', 'minimal_numeric_fallback'),
    },
    'ds-spatial-common-direction': {
        'direction_deg': ('2d0c89914a85e11ce0c9c466878713e2dc3df54d6a1b3655cb7a1506b649a948', 'composition_geometry', 'internal_exact'),
        'tolerance_deg': ('680f717655cee26bdbe26d91b089948b75fe90ef478b5c98f260b531b7057dbc', 'composition_geometry', 'internal_exact'),
    },
    'ds-spatial-common-region': {
        'padding': ('9f81d79eb0eda2d007cc3b2d14047fc8c3853b584a4444a9bec0f45e1c3613e2', 'composition_geometry', 'internal_exact'),
        'outside_gap': ('056c0eec47dff3b140f99ecb253d0bac4d86cd84dab62ff37ef055008f24b591', 'composition_geometry', 'internal_exact'),
    },
    'ds-spatial-crystalline-balance': {
        'zones': ('9cefaf03a967075b99db207d602423dd480241249ccb73d0ed17eef712d3da8a', 'spatial_density', 'internal_exact'),
        'min_weight': ('f584431729ab72cb317caac5e02bbc48cbd365f9696fc445721c0fd604975fb1', 'spatial_density', 'internal_exact'),
        'max_weight': ('2b46c335cc42fc459aa6c64230efaabdb8a93981512ac13c1bc7b82f604b2970', 'spatial_density', 'internal_exact'),
        'coverage': ('4a1b2e8bfb8d54de860245e4cfd065d7fb37d02677bbe5b03f7dd43d27e3e6f1', 'spatial_density', 'internal_exact'),
    },
    'ds-spatial-deep-space': {
        'near_m': ('3f030bcd7c31d2235159af4841b8f4ae6b59a3fcd96ad21c5ca965e5576d8dae', 'camera_optics', 'internal_exact'),
        'middle_m': ('c11aa9bf0c13875cedbd1d39d11721e03f88ba483a369efe0d4dd188c6e0c2a2', 'camera_optics', 'internal_exact'),
        'far_m': ('a26aecec8a732ecad471a9fa3eb38b8e1e3da824b9b06efc53d3e31dd0442a31', 'camera_optics', 'internal_exact'),
        'near_size': ('9896ac2a659d3ec785a5b1b33c9850a2e5c60c8639d98b952f39f59cdef85203', 'depth_geometry', 'internal_exact'),
        'far_size': ('ea0e6e5324f4bf8e4a7b4c51ea0c1a26290e31d5700a2e8c12376207f635f19b', 'depth_geometry', 'internal_exact'),
    },
    'ds-spatial-figure-ground-reversal': {
        'shared_pct': ('99423b6816fcaffd13cef52c366bb01e5d13fa733b490907fb43b4b80ab2df65', 'composition_geometry', 'internal_exact'),
        'contrast': ('03d06c491d0426bc8cf79512b049d08645caac9a79ae4d2f8990a767b3df9acd', 'composition_geometry', 'internal_exact'),
    },
    'ds-spatial-flat-space': {
        'layers': ('47ef4ebdbd4b852553a6c8ddfa9dc57f4905ec939e45c46dbf683460350c7ab3', 'exact_cardinality', 'verbal_exact_count'),
        'scale_change': ('82b3b1075b491381279fdb14310e5d3438f8294c5b178f71c492254d10f9b7bd', 'depth_geometry', 'internal_exact'),
        'overlap': ('97cddfc48992fe930c5cf396d10c05f2997ab097060c0d2882e4f623adbec680', 'depth_geometry', 'internal_exact'),
    },
    'ds-spatial-gestalt-closure': {
        'visible_pct': ('2303ef3460278358ea872fadb33006a8b2bc3c3ad7597e6619b4bf0b3eea56eb', 'composition_geometry', 'internal_exact'),
        'gap_count': ('df79ddd3f518b838be2b8c54f98deff2ba83c79377d5979e4ac47e7e4ecff54a', 'exact_cardinality', 'verbal_exact_count'),
        'max_gap_deg': ('7d05b0c70e905c9ff8d7bdb6a72a16bdaa67844c66740e90dc8fa1fc118b3bca', 'composition_geometry', 'internal_exact'),
    },
    'ds-spatial-isolation': {
        'group_gap': ('33bd611f7919125d0ec4e54f8cf85bfca2092471fb7f7157871baa742c1bec28', 'spatial_density', 'internal_exact'),
        'focal_gap': ('0c505cf5d58e9b1b676a482a3cf94b6b187fcc471acb3d400acecb95354438bb', 'spatial_density', 'internal_exact'),
    },
    'ds-spatial-isometric-projection': {
        'axis_length': ('bb64c4dfaacdd97456a655847f8345a0518e6f218fe4e23ae9602782f5efe40c', 'camera_optics', 'internal_exact'),
        'rotation_deg': ('5c636dadd520e938ad6e6cf219de1718ffe2aaac73226a6c5c0044aa3db9f421', 'camera_optics', 'internal_exact'),
    },
    'ds-spatial-layered-foreground': {
        'layers': ('f89e1621ac8cdd8b238e4e0e19a7161262f8ba2379e13ddebbf3723195393683', 'exact_cardinality', 'verbal_exact_count'),
        'max_occlusion': ('f82b0f1fa1bba87a99e73fc48a74762828707351e090282de339d20549ebc300', 'occlusion', 'internal_exact'),
        'opening': ('44053b4a887192234f2e7f3f52d37ce52748c05dbfc8b408edbc2f4f6ef92506', 'occlusion', 'internal_exact'),
        'offset': ('cd4c2d85167e8cf9208b35514435a83b353b3fe354ccc70a11ac8c7abc229343', 'occlusion', 'internal_exact'),
    },
    'ds-spatial-oblique-projection': {
        'recede_angle': ('dd399a6a697a4a8f34b06781968f4d6107f698094ccf7df667b54aa23c40c829', 'camera_optics', 'internal_exact'),
        'depth_scale': ('076a1c5965c57266cc89348c407c563deb72d3666b3183ffabc6b7778e2baca9', 'camera_optics', 'internal_exact'),
    },
    'ds-spatial-parallel-projection': {
        'scale': ('689100b937b7846034e0c13ace876ab178146199b183da3362a432b56d459ce5', 'camera_optics', 'internal_exact'),
        'margin': ('511e4a0e17634e9e44399cfcc62d97b483cd7828ddc075c47da14c17c0f94a35', 'camera_optics', 'internal_exact'),
    },
    'ds-spatial-value-masses': {
        'dark_pct': ('fd02f81f85b13f296e9c97c6da85438373b9e6e2646bc8f1592f310916a9ae4f', 'palette', 'minimal_numeric_fallback'),
        'mid_pct': ('03ff1a588ea2a42d0c843228390bfb3264812a269c3689a6ff29dafcd9ab5a21', 'palette', 'minimal_numeric_fallback'),
        'light_pct': ('b0a8097d8318042fc918d8e8a5ba419946537bab26c326ba0606466679deeb4a', 'palette', 'minimal_numeric_fallback'),
        'dark_ceiling': ('0d189258e67cbc5b2951d7bebbbfbc76140384d7142828a77d14ae7dba1538bb', 'palette', 'minimal_numeric_fallback'),
        'light_floor': ('cc406b269d966e98caccecf6dc702b3c6524b6c1b9a217802e29b7f9a40ad5aa', 'palette', 'minimal_numeric_fallback'),
        'light_islands': ('7edca6ff1f796cddad560c43e9f032d7ec4c486429a1e9329f40ec9e22043516', 'exact_cardinality', 'verbal_exact_count'),
    },
    'east-conceal-and-reveal': {
        'hidden_share': ('e987e9ca94b56dc7b9da2d2fae6eaa47698f2a823a4ab8a6ac87a5dd3d0bdd77', 'occlusion', 'internal_exact'),
    },
    'east-corner-scene': {
        'area': ('27cf2663926b66e7e6daf90349930ede863f63dba517275f945e50d4132c7e79', 'composition_geometry', 'internal_exact'),
    },
    'east-cropped-scene': {
        'visible': ('9b1bcd56251005b0714e18c726f08e918143c598923a31aad521116761db1cee', 'crop_and_edge', 'internal_exact'),
    },
    'east-deep-distance': {
        'layers': ('8c92eed6de574064cbfb352d2e4b80a299ae9b4190c1945d7003357bafec507b', 'exact_cardinality', 'verbal_exact_count'),
        'gap': ('9a42b5804f9ffb8049f8cd095e5436a4a02229d920341b23b91add97ed6359c3', 'composition_geometry', 'internal_exact'),
    },
    'east-high-distance': {
        'base_y': ('f4265f6729b9b73d35912e154c53b286157acf33832ab6d973a32ea79b9c65bd', 'composition_geometry', 'internal_exact'),
        'summit_y': ('07c3364951620c04e84680615a02becddd7a012d670f2118cccaed2cb7764ff4', 'composition_geometry', 'internal_exact'),
    },
    'east-host-and-guest': {
        'host_weight': ('1aa985d32014b8128837d63f96fd69812a42815234f07b6b511aac07b7e0159f', 'visual_priority', 'internal_exact'),
        'guest_weight': ('9abfb3eb1ea9e5813146073913d41fe9117ecbd4f94186758e1da042c276e4f3', 'visual_priority', 'internal_exact'),
    },
    'east-lean-and-upright': {
        'angle': ('b6499319e4cc5e4190fb8bbbf1738cba635df2c6e44a3d7d1bdef37113932997', 'composition_geometry', 'internal_exact'),
        'gap': ('da493110e4239832cb20267b4da7173c3d270e9a6333f76c5155d7fefd9376aa', 'composition_geometry', 'internal_exact'),
    },
    'east-level-distance': {
        'horizon_y': ('9b371ee712f3aa146eea68d1c195e1c9b53b874d8fc68577f834d5deee54649b', 'composition_geometry', 'internal_exact'),
        'open_width': ('4ddc187b598c8314bc9c983ce4aafc4f7634285c8c4dc1ac5f9633898047ab61', 'composition_geometry', 'internal_exact'),
    },
    'east-opening-and-closing': {
        'open_share': ('fcb916c702cc7dd154bc52bed481529e5e42c8997403a94b83f5285454c6dd4a', 'composition_geometry', 'internal_exact'),
        'throat': ('d3bed43bf695dde681fa686e193c5e695ecc0de612f0a6fd2cc76ed0a09ade91', 'composition_geometry', 'internal_exact'),
    },
    'east-scattered-viewpoints': {
        'zones': ('564c567a129711eec43d29d1053bfce80c1ef33b9a922869fe321c8976949cca', 'exact_cardinality', 'verbal_exact_count'),
    },
    'east-selected-branch': {
        'width': ('5b9d788193e52868aebbb80ca4a771633d47800ee077a79cf122cfcfdbc02a98', 'composition_geometry', 'internal_exact'),
        'air': ('45fe7be183c5bbe382aacbbe292f238b2d2ac4a383a821c51092d040449b8097', 'composition_geometry', 'internal_exact'),
    },
    'east-solid-and-void': {
        'solid_detail': ('891c382108149f74e5be8cf5f02f06795363727c2cfae41a2756f5c2a855e4b0', 'depth_geometry', 'internal_exact'),
        'void_detail': ('6961bd43ad326646068bdd0a3262b6bb775681378b24e9092290f34faccddf48', 'depth_geometry', 'internal_exact'),
    },
    'east-three-distances': {
        'dominance': ('3f6cf39b5d3b5313783ed4a93f468df179f77f306deac08109be0742905c6592', 'composition_geometry', 'internal_exact'),
    },
    'east-two-banks': {
        'water': ('8b9ef44ae44bc18007f9e060882742ea923cef52f92bfb3e895cefb880f3ddcd', 'composition_geometry', 'internal_exact'),
        'offset': ('657e76fb1b2aeb69714c8cda9df48357a4ec6538d5920dc076aa8c866a1eefc3', 'composition_geometry', 'internal_exact'),
    },
    'east-white-as-form': {
        'share': ('86285ce65b92d98cc13b497a8378a466bf7a048f9e87dc83afeecdd920067914', 'spatial_density', 'internal_exact'),
        'neck': ('50210c7795906bb524c4f8567f90c07bd9a485adcbc1b961fc92834a83e00f53', 'spatial_density', 'internal_exact'),
    },
    'pattern-alternating': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('f63395bdf5b9e7bee33a540c7f557590b7f428ecc10e12190645f6e25807d53c', 'exact_cardinality', 'verbal_exact_count'),
    },
    'pattern-branch': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'branches': ('866cff688633b2db65cde8b5195a3cc1f10efe07c55fd3d614a8e34ef5596767', 'exact_cardinality', 'verbal_exact_count'),
        'junction_level': ('062fa9e6bd0d8d0026989eba2f386c8259259312971b1268158258894f375986', 'composition_geometry', 'internal_exact'),
    },
    'pattern-cascade': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('7aec454befd139d7e308205d2be0adf84d698181fa351a124002c83802ad1de9', 'exact_cardinality', 'verbal_exact_count'),
        'start_scale': ('d3788e8ba314536044a8f71195b36a2c6ccaba9ad846503b40f941bb59de1836', 'composition_geometry', 'internal_exact'),
        'end_scale': ('89930a10567cca44455bac16bf0dcd8c69d6c91737434bd3fc74a8ffc3f0eee5', 'composition_geometry', 'internal_exact'),
        'spacing_power': ('f62c760cc1fa14d8b5c547f9d100a2b9fba56a6a2163a76fa9198dcdce2d1514', 'composition_geometry', 'internal_exact'),
    },
    'pattern-checkerboard': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'rows': ('a27bfb1832434d01819cd6e2dfc38ef8d8516e2c4d24643888b5634468d75ccb', 'exact_cardinality', 'verbal_exact_count'),
        'columns': ('3ecee32dd8f00f964906d216de77c175f8152082397b5acbd039a50569bf73d0', 'exact_cardinality', 'verbal_exact_count'),
    },
    'pattern-concentric': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'rings': ('8869ae6c220b6dd4429e31850919730debd472c3b00232997bcbf60311ac1799', 'exact_cardinality', 'verbal_exact_count'),
        'inner_ratio': ('1db77768fd7ab5b464cd264d1eaa6a4d0b45e7f712ef57041b8e01f9be9504a1', 'composition_geometry', 'internal_exact'),
    },
    'pattern-diamond': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
    },
    'pattern-dual-axis': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'axis_a_deg': ('e435c89f2c0292fd9f27acfc2a2e82988e9c9efa90d8965080f390c232758299', 'composition_geometry', 'internal_exact'),
        'axis_b_deg': ('3a542a254d3f4573bf2fa094114cc007e7b97f969fb01ed8addab9229640eacb', 'composition_geometry', 'internal_exact'),
    },
    'pattern-grid': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'rows': ('b72d03376c4e7d4913f3fe125a0a07cda95a0e7fff0a6a00c0a67d977ca2616d', 'exact_cardinality', 'verbal_exact_count'),
        'columns': ('3ecee32dd8f00f964906d216de77c175f8152082397b5acbd039a50569bf73d0', 'exact_cardinality', 'verbal_exact_count'),
    },
    'pattern-odd': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('f70b1bf754ddea4e426f2ebb61594ab9bd5472994a2d4ab7333a64a4dba6832b', 'exact_cardinality', 'verbal_exact_count'),
    },
    'pattern-off-axis': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'offset': ('907832ce97ec5a30fa9858cc89e9280d30eb525f15fd84b4cebdec30b59d8379', 'composition_geometry', 'internal_exact'),
        'tilt': ('36b1ede5a9de330780ba92da0399b5e7bb10c38e8abe95b8bf6616e03e36374b', 'composition_geometry', 'internal_exact'),
    },
    'pattern-progressive': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('7aec454befd139d7e308205d2be0adf84d698181fa351a124002c83802ad1de9', 'exact_cardinality', 'verbal_exact_count'),
        'start_scale': ('ceed6d9ccfb77f2cbec53131df93edd93e40c063ffc36760b5fdfb42d240d5f9', 'composition_geometry', 'internal_exact'),
        'end_scale': ('084e305359a10e4313acad47728d62a215e15a36fb14964853a2b22e00dd21e7', 'composition_geometry', 'internal_exact'),
    },
    'pattern-quadrants': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'split_x': ('82578b8b9c86f5923e77b61a61aa762665ed7baf6ae9788de2608be3e3bf9240', 'composition_geometry', 'internal_exact'),
        'split_y': ('faa837b70dfb805829444f93fab911b432a56ce36c64990df5bb47309f7e249f', 'composition_geometry', 'internal_exact'),
    },
    'pattern-radial': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('8d55569604d1424ee093300fcc1457b73480298a2fe93fd6b7358f5fb1dda0ef', 'exact_cardinality', 'verbal_exact_count'),
        'phase_deg': ('9b8d69c3c9eab382ae15bab997f372f977db972a6285ae0e182ce5e3a32a0e66', 'composition_geometry', 'internal_exact'),
    },
    'pattern-random': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('8d55569604d1424ee093300fcc1457b73480298a2fe93fd6b7358f5fb1dda0ef', 'exact_cardinality', 'verbal_exact_count'),
        'seed': ('bd77a0c43d4aa74e5623aa5a5be656941445745227c87f9845e31a3a7d13bc26', 'algorithmic_control', 'internal_exact'),
        'jitter': ('926f5554dbf52954231b4262be73be157db61b4540bef4bdd4a66330f9cc6295', 'composition_geometry', 'internal_exact'),
        'scale_jitter': ('208288b04268b33104c32bf498d49d3c3dee629fe1e6388c648f4a3afe571aca', 'composition_geometry', 'internal_exact'),
    },
    'pattern-scatter': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'count': ('c7d164ebecda8ba2aa596ef11c4d72e84b01cc4a312f7bf0799d6f8c4069c1f0', 'exact_cardinality', 'verbal_exact_count'),
        'seed': ('bd77a0c43d4aa74e5623aa5a5be656941445745227c87f9845e31a3a7d13bc26', 'algorithmic_control', 'internal_exact'),
        'min_gap': ('1c4dde68c4d38c2d32bdca143446612d4441c0749fffa8d6b5db0000702c549b', 'composition_geometry', 'internal_exact'),
    },
    'pattern-stair': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'steps': ('70e1a2876ca8f4c33c32a82741fb1e3fdaa271571ad9d3a256f58d310ca53c33', 'exact_cardinality', 'verbal_exact_count'),
    },
    'pattern-t': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'junction': ('1df84060a9eaa22e4792b8f669e10dbb2b069925f8b8e8a044c100e54a538232', 'composition_geometry', 'internal_exact'),
    },
    'pattern-triangle': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
    },
    'pattern-v': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'vertex': ('ba256157235efd1d85d482e198547f35ceedbf9ee1ae43b5026ca294acf813a3', 'composition_geometry', 'internal_exact'),
    },
    'pattern-wave': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'cycles': ('ace048e7407e010adc3344a111908a094b6701f6c838ae0933cb665d445ed1a1', 'exact_cardinality', 'verbal_exact_count'),
        'amplitude': ('405ecfcc794a7aff8e723638af3736614a0382ebcad275c0b5c71bce34d4353f', 'composition_geometry', 'internal_exact'),
    },
    'pattern-zigzag': {
        'center_x': ('d5018afa4ec3a0b2629baa3381f5a1b65548ee55603efbe5ff7588dfbf67cfa8', 'composition_geometry', 'internal_exact'),
        'center_y': ('fa30339f964f974c48eccedcecac07d38e688d08cd97e77c21e7ef6df17c2f95', 'composition_geometry', 'internal_exact'),
        'width': ('8559d047e46ff2e80d3a2b3dcf745f38d64af755c876d5e37471bece900b92c5', 'composition_geometry', 'internal_exact'),
        'height': ('022768f42b81a6b931c8da10f939b1078d5f7838a8cdc32a497048bfb878264b', 'composition_geometry', 'internal_exact'),
        'teeth': ('178a069515a7aa13792fdaa3f400cb8656b46da7c220f29f0a8a53e1b9cb91f9', 'exact_cardinality', 'verbal_exact_count'),
    },
}

# Bind semantic prose to the reviewed complete method definition as well.
RECIPE_FINGERPRINTS = {
    'atl-23-805cfd83f42f': 'f8ebb5a7ffb19b191ed750c8f415799df460eea6bf8bb97a3f4dfb22e36fc0f0',
    'atl-24-45661931616b': '924bf503c7c0c58b26aa70260cdc1c216a98e38006c00ab3e6de20ad2c2489d6',
    'atl-24-834333d32ac5': '9d84e24335f04c581da531419ae53cc30cf9151325d17898a1245ead3a5b5a76',
    'atl-24-cd2c94e41883': 'a2353c234e29a647071582289ef6ca5612d1df8613d093acfa088b7973d97655',

    'atl-24-41addcea8244': 'ca5ce03fc9ebaef34d8458d6548b4a4c5f31e6e217d7c9d1efa4bf90dde21da0',
    'atl-21-efafee3c58cf': '7511d5bdf54715de27eaf6136d40ab9adab1db32ce8f82cccac6ae9a7e045568',
    'atl-21-ed273f18e9e6': '56c9d619459499d2f9f4eaebf57123c271a0674ec5f119cdd944e79158521f45',
    'atl-21-ad5e11d6c7f6': 'ddbc800b9f9db728c6f41b24c9954280b547c00dbeb1d5b38588eb311c8e1f37',
    'atl-21-7d6f14ef8165': '0a2c129f0f3c337c191a1721f06eba0535911d6625020a4405bf3c86d082a7a8',
    'atl-21-7c38139f1f50': '3770997de92030d12681a8534ea502dae8056159501679308ff0e687b9719dca',
    'atl-21-65080a47f582': '54b2d1ba11496fc5a5a38f306f5e5e33abe8ea097cc42b8ac933a4ecf4bad5a7',
    'atl-21-160fed5e154c': 'fd4d298a10a995d0fe9da607d80ef2d5e1d071a48c974d8978d5b5aec752bff3',
    'atl-21-03525b87cb96': '0ba46799256ecec1037b64aafa6bf0c84e226dbc7fdd4a9ed385e1f79b0982ff',
    'atl-15-cb4cb8001760': 'b82b3c69f174127bcbb6ad3e023c84493a6379403b8755fdad73ac27d70e5030',
    'atl-15-8f455264550e': 'b1da9c440f098db2f50fa48817e73b362a460e09079b80075c83dce2011f895b',
    'atl-15-51dd05a9d11a': '62903ffd5ee68a0be9e0340c07ed383c9b1a7b8eb64b138894c32394cac696ff',
    'atl-05-1d520a8d7878': '5bef7b88afb32dc54655dd0644d93e011fbade44525bd596e412d66aa56f598e',
    'atl-05-4d25c7c404fb': '9d9787d96699c16275028ef07199c91a71725b1c130b0087137c593accc25ade',
    'atl-05-64180b8145da': '5292e8842d2d1c14f14088b5a81dd7ba057d6301d9a8c23aa8d701f4d16b4d1b',
    'atl-05-6abebc6447ca': '2fd079f97d38ba7169fd90bb8e456a89d35c30b6584f198a797b87419b8d1175',
    'atl-05-8da5252e6c84': '50e75e2296798cba50dd659dd3e71eecc137e4ec3395d08368d1ac69011ab7df',
    'atl-05-8ef63f2feb17': '09c00555e08e263618a69231c73e957a1015e8d3bed272c5e2064bd077a700a0',
    'atl-05-c808a8a8d8cf': 'a3fc258542c5807259de0cf461fce8c116fcbe3b23fe0267630598912e35f1b8',
    'atl-05-e732d82bc90e': '01176040aa729d098e9114ee813449b421a02362e288882f3a18046e0adea7d9',
    'atl-05-e7e9ee49d08d': '25792f18efbea4a90208e7473642ebe7540d927f0cfeb4416b7f1e8313a3bfe4',
    'atl-06-13c4de06fe02': 'd493ea013a533d27043cbb5061f8cddf8abc215c3b48f7790736f2aa19fd50d7',
    'atl-06-5f3b9a77454d': '0bca7c098976625ab4bac44c45c186fda6dc75b69405911e3c71bec455cb70a3',
    'atl-06-8da9c16389c7': '19516637e62dc2cf2460442b05cd2b73495e87b0b0e80241d8122d7936f81680',
    'atl-06-ae49eeb600de': '4139db449323cfc45408fd29f911bd2997ec62eacd0f25b054d2ee04a74beb0e',
    'atl-06-b5a77a947e00': '2d1b696f08e54d95e572e004c4ee6bfb35e9cf27bb42ac520a3d66ec40ed63ba',
    'atl-06-d3ccce0b5d3d': '35a2dbf0da525c3bd5240f9aa5a620b14969d25d04504ae6e0146261aa91cd34',
    'atl-07-118e4d7e0c71': '85bf6def2414749d4b61823e9782964a7f577c180f6953661108cfb53dbe2a5f',
    'atl-07-2d8e9bd44287': 'ac830ef04d2d8aa325eeb7690a77a27b4316e02c14aa37ecb68ad29885324905',
    'atl-07-414ec40d6fac': '007176bc436c3da59bdf82b7066ed1fcf6d664a9d0f23e6db09e3362d1fa6f3d',
    'atl-07-51d9431de0bc': '75ad785af1f9bf67ace11c8ec596a63f24359f5ff29ee5d38521d21c27328bef',
    'atl-07-6f80759c986f': '0889e5e8ed35742778b4bc61f33764058a3f62d575a4b76017be9fd48d55aa09',
    'atl-07-7b1087dae1ae': '87ea9b26580673ae4bbc31431acfe1bdea996786b7ff21b6e6b761254c98c905',
    'atl-07-8573f1f98cd8': 'f928d344d70ecd781dd0cb524a1a5446b4fff37b3c1e4045f4dde97fc53de765',
    'atl-10-3282b86b994b': 'f8284c1cb60109fe2d328c712f47b39b761bcf81b6d86be6157d8f311c8ad556',
    'atl-10-3d74d23ceef5': '6addc7a31be46628be326195c628d75e84065fa5f5d08932d4555a770369360b',
    'atl-10-41f985967b2d': '66ac2c56e87a916969365979a5b871d2926b818a9676bec00b545e3cbcd5d007',
    'atl-10-8f93374b2b40': 'a3ccb69b6d32cdc60d372530f53df6d45828c8aa92a7c2b66d905a5ce91c311f',
    'atl-10-9da784553e1d': '7791f23e8b40e2d35ad98858e656fdcdcfc6b36331db30c43b038f767cdc88be',
    'atl-10-9ffa86958298': 'e966a2b4fddae15475db30b4d1025682e64a0de1511b38b1eb919aac8d5f71cf',
    'atl-10-ba97a56853b5': '12feecc323265aa9b08829d8141d8728ebffb950d1e2e2c3752d31e1da2b8de6',
    'atl-10-fea310b59005': 'cecab604e5171d56303ee26748afcc294d8a47f8ec9416eec8cf486662872dbc',
    'atl-17-314529bdb61a': '23d7c5e68c7ca417a01402b32037300f9a398476d5f1efb7aa187f29d557de88',
    'atl-17-593af56a534d': '42d1c4796275c687b78a19376bcc04bea2730611819de4a34f6e12b7b822e1e6',
    'atl-17-e21e03f2006b': 'ea2ed88086d0bb78ab468fca3d73e7a5ee99d567115fce184efdfda858b8d9a5',
    'atl-20-06bff2374ae9': '396058ceb80420e2667c8bfac4cf7f209e386c4dcd6094f775b4baf0bebd422f',
    'atl-20-0d8dc5c6e0fb': 'add9a8f225f38fb20cc80cc6e772ca4867674d710763228486c80850c2e1b19e',
    'atl-20-9a2668c6bb56': '591a0b3d4f9b1aa99ea558e3ad7d40884ba98a4ce7660295cce321f344ab2227',
    'ds-aesthetic-black-white-points': '999b0f2dab60ca77abab1c01a81c7811d9740b679f53ca918daee262a7ffbacf',
    'ds-aesthetic-colour-treatment': '6aefc6daec3eb536c59d8d88a6ebdeddb4faf7615d978a526437d8cc723a657e',
    'ds-aesthetic-tonal-scale': '096e23f70338df716b61a21b5cde0b6d5bcfd68a84be6498079ace3012158e48',
    'ds-impact-cold-warm-collision': 'b5c2dc44cbb98a6eb90cd103735ad31557fa9eec2b621d07f6e106940a68e0c4',
    'ds-impact-one-anomaly': '70eac2419222155e8ced6f1b95e7c021c4193fc5f7702f25d0dd9c4fe3272977',
    'ds-impact-single-source-chamber': '318c50b31297519c20b5df392bb3bd82e7abefca34dd8f0e2ca3f87427815fe7',
    'ds-impact-volumetric-cathedral': 'df520b9d03e1f1909c593d135a31cabb95f804a8cd5e5a06bf3c2e49a07d1039',
    'ds-post-film-edge-leak': 'b1ff1c1806c5418950bb5afb5a42ae4f456519a319ddbf4abbc71612ff02fa31',
    'ds-post-local-colour-mist': '3e3a6ca3addebcec31fce08e82d5f537f1448167feb8477b2ad8a070d7f221da',
    'ds-post-retro-edge-falloff': '2ade7bdc4022fa99ec829530e1833fbd70dc218593aa30a7d45bf0155e1160d5',
}
