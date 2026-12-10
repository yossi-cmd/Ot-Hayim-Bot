<?php
/**
 * Code Snippets → Add New → PHP Snippet → Run snippet everywhere
 *
 * REST:
 *   POST /wp-json/otbot/v1/translate
 *   Auth: Application Password (אותו משתמש upload)
 *   Body JSON:
 *     {
 *       "from_post": 7680,
 *       "lang": "en"
 *     }
 *
 * מחזיר את מזהה הטיוטה בשפה החדשה, מקושרת בפולילנג למקור.
 * מעתיק תוכן, תמונה ראשית, טקסונומיות ומטא (חוץ ממפתחות פנימיים של פולילנג).
 * לא משנה כותרת / סלאג / תרגום טקסט — את זה עושה הבוט אחרי יצירת התרגום.
 *
 *   POST /wp-json/otbot/v1/designer
 *   יוצר מונח font-designers בעברית ובאנגלית, ממלא מטא, ומקשר בפולילנג.
 *   Body JSON: { "he": { "name", "slug", "description", "meta" }, "en": { ... } }
 */

add_action(
	'rest_api_init',
	static function () {
		register_rest_route(
			'otbot/v1',
			'/translate',
			array(
				'methods'             => 'POST',
				'callback'            => 'otbot_rest_create_translation',
				'permission_callback' => 'otbot_rest_translate_permission',
				'args'                => array(
					'from_post' => array(
						'required'          => true,
						'type'              => 'integer',
						'sanitize_callback' => 'absint',
					),
					'lang'      => array(
						'required'          => false,
						'type'              => 'string',
						'default'           => 'en',
						'sanitize_callback' => 'sanitize_key',
					),
				),
			)
		);

		register_rest_route(
			'otbot/v1',
			'/designer',
			array(
				'methods'             => 'POST',
				'callback'            => 'otbot_rest_create_designer',
				'permission_callback' => 'otbot_rest_designer_permission',
			)
		);
	}
);

/**
 * @param WP_REST_Request $request Request.
 * @return bool|WP_Error
 */
function otbot_rest_translate_permission( $request ) {
	if ( ! is_user_logged_in() ) {
		return new WP_Error( 'otbot_forbidden', 'נדרשת התחברות', array( 'status' => 401 ) );
	}

	$from_id = absint( $request['from_post'] );
	if ( ! $from_id || ! current_user_can( 'edit_post', $from_id ) ) {
		return new WP_Error( 'otbot_forbidden', 'אין הרשאה לערוך את פוסט המקור', array( 'status' => 403 ) );
	}

	return true;
}

/**
 * @param WP_REST_Request $request Request.
 * @return WP_REST_Response|WP_Error
 */
function otbot_rest_create_translation( $request ) {
	if ( ! function_exists( 'pll_set_post_language' ) || ! function_exists( 'pll_save_post_translations' ) ) {
		return new WP_Error( 'otbot_no_polylang', 'פולילנג לא פעיל', array( 'status' => 500 ) );
	}

	$from_id = absint( $request['from_post'] );
	$lang    = sanitize_key( (string) $request['lang'] );
	if ( ! $lang ) {
		$lang = 'en';
	}

	$source = get_post( $from_id );
	if ( ! $source || 'trash' === $source->post_status ) {
		return new WP_Error( 'otbot_missing_source', 'פוסט המקור לא נמצא', array( 'status' => 404 ) );
	}

	$languages = function_exists( 'pll_languages_list' ) ? pll_languages_list() : array();
	if ( $languages && ! in_array( $lang, $languages, true ) ) {
		return new WP_Error(
			'otbot_bad_lang',
			'שפה לא מוכרת: ' . $lang,
			array( 'status' => 400, 'languages' => $languages )
		);
	}

	if ( function_exists( 'pll_get_post_language' ) && ! pll_get_post_language( $from_id ) ) {
		$default = function_exists( 'pll_default_language' ) ? pll_default_language() : 'he';
		pll_set_post_language( $from_id, $default ? $default : 'he' );
	}

	$existing = function_exists( 'pll_get_post' ) ? pll_get_post( $from_id, $lang ) : 0;
	if ( $existing ) {
		return rest_ensure_response(
			array(
				'id'        => (int) $existing,
				'from_post' => $from_id,
				'lang'      => $lang,
				'created'   => false,
				'edit_link' => get_edit_post_link( $existing, 'raw' ),
			)
		);
	}

	$source_lang = function_exists( 'pll_get_post_language' ) ? pll_get_post_language( $from_id ) : '';
	if ( $source_lang && $source_lang === $lang ) {
		return new WP_Error( 'otbot_same_lang', 'פוסט המקור כבר בשפה המבוקשת', array( 'status' => 400 ) );
	}

	$translations = function_exists( 'pll_get_post_translations' ) ? pll_get_post_translations( $from_id ) : array();
	if ( ! is_array( $translations ) ) {
		$translations = array();
	}
	if ( $source_lang && empty( $translations[ $source_lang ] ) ) {
		$translations[ $source_lang ] = $from_id;
	}

	$postarr = array(
		'post_title'     => $source->post_title,
		'post_content'   => $source->post_content,
		'post_excerpt'   => $source->post_excerpt,
		'post_status'    => 'draft',
		'post_type'      => $source->post_type,
		'post_author'    => get_current_user_id() ? get_current_user_id() : (int) $source->post_author,
		'comment_status' => $source->comment_status,
		'ping_status'    => $source->ping_status,
		'menu_order'     => (int) $source->menu_order,
		'post_password'  => $source->post_password,
	);

	if ( function_exists( 'pll_insert_post' ) ) {
		$new_id = pll_insert_post(
			array_merge(
				$postarr,
				array(
					'translations' => $translations,
				)
			),
			$lang
		);
	} else {
		$new_id = wp_insert_post( $postarr, true );
		if ( ! is_wp_error( $new_id ) ) {
			pll_set_post_language( $new_id, $lang );
			$translations[ $lang ] = (int) $new_id;
			pll_save_post_translations( $translations );
		}
	}

	if ( is_wp_error( $new_id ) ) {
		return $new_id;
	}

	$new_id = (int) $new_id;
	if ( $new_id <= 0 ) {
		return new WP_Error( 'otbot_insert_failed', 'יצירת תרגום נכשלה', array( 'status' => 500 ) );
	}

	// Ensure the translation group is complete even if pll_insert_post ignored translations.
	$translations[ $lang ] = $new_id;
	if ( $source_lang ) {
		$translations[ $source_lang ] = $from_id;
	}
	pll_set_post_language( $new_id, $lang );
	pll_save_post_translations( $translations );

	$thumb_id = get_post_thumbnail_id( $from_id );
	if ( $thumb_id ) {
		set_post_thumbnail( $new_id, $thumb_id );
	}

	otbot_copy_post_taxonomies( $from_id, $new_id, $lang );
	otbot_copy_post_meta( $from_id, $new_id );

	/**
	 * מאפשר לסנכרון של JetEngine / פולילנג פרו לרוץ אחרי ההעתקה.
	 *
	 * @param int    $new_id  New post ID.
	 * @param int    $from_id Source post ID.
	 * @param string $lang    Target language slug.
	 */
	do_action( 'otbot_after_create_translation', $new_id, $from_id, $lang );

	return rest_ensure_response(
		array(
			'id'        => $new_id,
			'from_post' => $from_id,
			'lang'      => $lang,
			'created'   => true,
			'edit_link' => get_edit_post_link( $new_id, 'raw' ),
		)
	);
}

/**
 * @param int    $from_id Source.
 * @param int    $to_id   Target.
 * @param string $lang    Target language.
 */
function otbot_copy_post_taxonomies( $from_id, $to_id, $lang ) {
	$taxonomies = get_object_taxonomies( get_post_type( $from_id ) );
	foreach ( $taxonomies as $taxonomy ) {
		if ( in_array( $taxonomy, array( 'language', 'post_translations' ), true ) ) {
			continue;
		}

		$term_ids = wp_get_object_terms( $from_id, $taxonomy, array( 'fields' => 'ids' ) );
		if ( is_wp_error( $term_ids ) || ! $term_ids ) {
			continue;
		}

		$mapped = array();
		foreach ( $term_ids as $term_id ) {
			$translated = ( function_exists( 'pll_get_term' ) ) ? pll_get_term( (int) $term_id, $lang ) : 0;
			$mapped[]   = $translated ? (int) $translated : (int) $term_id;
		}

		wp_set_object_terms( $to_id, array_values( array_unique( array_filter( $mapped ) ) ), $taxonomy, false );
	}
}

/**
 * @param int $from_id Source.
 * @param int $to_id   Target.
 */
function otbot_copy_post_meta( $from_id, $to_id ) {
	$all = get_post_meta( $from_id );
	if ( ! is_array( $all ) ) {
		return;
	}

	$skip_exact = array(
		'_edit_lock',
		'_edit_last',
		'_thumbnail_id',
		'_wp_old_slug',
		'_wp_trash_meta_status',
		'_wp_trash_meta_time',
	);

	foreach ( $all as $key => $values ) {
		if ( ! is_string( $key ) || $key === '' ) {
			continue;
		}
		if ( in_array( $key, $skip_exact, true ) ) {
			continue;
		}
		if ( 0 === strpos( $key, '_pll_' ) || 0 === strpos( $key, 'pll_' ) ) {
			continue;
		}

		delete_post_meta( $to_id, $key );
		foreach ( (array) $values as $value ) {
			add_post_meta( $to_id, $key, maybe_unserialize( $value ) );
		}
	}
}

/**
 * @return bool|WP_Error
 */
function otbot_rest_designer_permission() {
	if ( ! is_user_logged_in() ) {
		return new WP_Error( 'otbot_forbidden', 'נדרשת התחברות', array( 'status' => 401 ) );
	}

	if ( ! current_user_can( 'manage_categories' ) ) {
		return new WP_Error( 'otbot_forbidden', 'אין הרשאה לנהל מעצבים', array( 'status' => 403 ) );
	}

	return true;
}

/**
 * @param WP_REST_Request $request Request.
 * @return WP_REST_Response|WP_Error
 */
function otbot_rest_create_designer( $request ) {
	if ( ! function_exists( 'pll_set_term_language' ) || ! function_exists( 'pll_save_term_translations' ) ) {
		return new WP_Error( 'otbot_no_polylang', 'פולילנג לא פעיל', array( 'status' => 500 ) );
	}

	$payload = $request->get_json_params();
	if ( ! is_array( $payload ) ) {
		return new WP_Error( 'otbot_bad_designer', 'גוף הבקשה אינו תקין', array( 'status' => 400 ) );
	}

	$he = isset( $payload['he'] ) && is_array( $payload['he'] ) ? $payload['he'] : null;
	$en = isset( $payload['en'] ) && is_array( $payload['en'] ) ? $payload['en'] : null;
	if ( ! $he || ! $en ) {
		return new WP_Error( 'otbot_bad_designer', 'חסרים מונחים בעברית ובאנגלית', array( 'status' => 400 ) );
	}

	$he_id = otbot_insert_designer_term( $he, 'he' );
	if ( is_wp_error( $he_id ) ) {
		return $he_id;
	}

	$en_id = otbot_insert_designer_term( $en, 'en' );
	if ( is_wp_error( $en_id ) ) {
		wp_delete_term( (int) $he_id, 'font-designers' );
		return $en_id;
	}

	pll_save_term_translations(
		array(
			'he' => (int) $he_id,
			'en' => (int) $en_id,
		)
	);

	return rest_ensure_response(
		array(
			'he' => otbot_designer_term_payload( (int) $he_id ),
			'en' => otbot_designer_term_payload( (int) $en_id ),
		)
	);
}

/**
 * @param array  $data Term fields.
 * @param string $lang Language slug.
 * @return int|WP_Error
 */
function otbot_insert_designer_term( $data, $lang ) {
	$name        = sanitize_text_field( isset( $data['name'] ) ? (string) $data['name'] : '' );
	$slug        = sanitize_title( isset( $data['slug'] ) ? (string) $data['slug'] : '' );
	$description = wp_kses_post( isset( $data['description'] ) ? (string) $data['description'] : '' );
	if ( '' === $name || '' === $slug ) {
		return new WP_Error( 'otbot_bad_designer', 'חסרים שם או מזהה כתובת', array( 'status' => 400 ) );
	}

	$languages = function_exists( 'pll_languages_list' ) ? pll_languages_list() : array();
	if ( $languages && ! in_array( $lang, $languages, true ) ) {
		return new WP_Error( 'otbot_bad_lang', 'שפה לא מוכרת: ' . $lang, array( 'status' => 400 ) );
	}

	$existing = get_term_by( 'slug', $slug, 'font-designers' );
	if ( $existing ) {
		return new WP_Error(
			'otbot_designer_exists',
			'כבר קיים מעצב עם המזהה ' . $slug,
			array( 'status' => 409 )
		);
	}

	$created = wp_insert_term(
		$name,
		'font-designers',
		array(
			'slug'        => $slug,
			'description' => $description,
		)
	);
	if ( is_wp_error( $created ) ) {
		return $created;
	}

	$term_id = (int) $created['term_id'];
	pll_set_term_language( $term_id, $lang );
	otbot_update_designer_meta( $term_id, isset( $data['meta'] ) ? $data['meta'] : array() );
	return $term_id;
}

/**
 * @param int   $term_id Term ID.
 * @param mixed $meta    Meta payload.
 */
function otbot_update_designer_meta( $term_id, $meta ) {
	if ( ! is_array( $meta ) ) {
		$meta = array();
	}

	if ( array_key_exists( 'men-or-women', $meta ) ) {
		update_term_meta( $term_id, 'men-or-women', sanitize_text_field( (string) $meta['men-or-women'] ) );
	}
	if ( array_key_exists( 'image-designer', $meta ) ) {
		update_term_meta( $term_id, 'image-designer', esc_url_raw( (string) $meta['image-designer'] ) );
	}

	$social = array();
	if ( isset( $meta['social'] ) && is_array( $meta['social'] ) ) {
		foreach ( $meta['social'] as $key => $item ) {
			if ( ! is_array( $item ) ) {
				continue;
			}
			$index = sanitize_key( (string) $key );
			if ( '' === $index ) {
				continue;
			}
			$social[ $index ] = array(
				'icon'        => esc_url_raw( isset( $item['icon'] ) ? (string) $item['icon'] : '' ),
				'social-name' => sanitize_text_field( isset( $item['social-name'] ) ? (string) $item['social-name'] : '' ),
				'link'        => esc_url_raw( isset( $item['link'] ) ? (string) $item['link'] : '' ),
				'first-name'  => sanitize_text_field( isset( $item['first-name'] ) ? (string) $item['first-name'] : '' ),
			);
		}
	}

	update_term_meta( $term_id, 'social', $social );
}

/**
 * @param int $term_id Term ID.
 * @return array
 */
function otbot_designer_term_payload( $term_id ) {
	$term = get_term( $term_id, 'font-designers' );
	$link = ( $term && ! is_wp_error( $term ) ) ? get_term_link( $term ) : '';
	if ( is_wp_error( $link ) ) {
		$link = '';
	}

	return array(
		'id'        => (int) $term_id,
		'name'      => ( $term && ! is_wp_error( $term ) ) ? $term->name : '',
		'slug'      => ( $term && ! is_wp_error( $term ) ) ? $term->slug : '',
		'link'      => $link,
		'edit_link' => admin_url( 'term.php?taxonomy=font-designers&tag_ID=' . (int) $term_id . '&post_type=fonts' ),
	);
}
