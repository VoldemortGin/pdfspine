//! Image path facade — `Pixmap`, `get_pixmap`, `extract_image`, image-document
//! opening (PRD §3.3 / §8.10). The PyO3 layer calls these free functions; the
//! orphan rule forbids inherent `impl Page` here.

use std::sync::Arc;

use pdf_core::geom::{IRect, Matrix};
use pdf_core::page::Page;
use pdf_core::{DocumentStore, Limits, ObjRef};

use pdf_image::getpixmap;
use pdf_image::imagedoc;
use pdf_render::{render_page, DisplayList as RenderDisplayList, RenderOptions};

use crate::error::{Error, Result};

// Re-export the value types the bindings need so they depend only on `pdf-api`.
pub use pdf_image::getpixmap::ExtractedImage;
pub use pdf_image::imagedoc::{ImageDocument, ImageFormat, ImageProfile};
pub use pdf_image::pixmap::{Colorspace, Pixmap};

/// The `Page.get_pixmap` request parameters (PyMuPDF, PRD §8.11). `matrix` and
/// `dpi` are alternative scales (dpi wins); `colorspace`/`alpha`/`clip` mirror
/// PyMuPDF. The bindings build this from the Python kwargs.
#[derive(Clone, Debug)]
pub struct RenderArgs {
    /// The render matrix (scale/rotate). Ignored when `dpi` is set.
    pub matrix: Matrix,
    /// Optional DPI → uniform `dpi/72` scale (overrides `matrix`).
    pub dpi: Option<u32>,
    /// The output colorspace (Gray / RGB / CMYK).
    pub colorspace: Colorspace,
    /// Whether the output carries an alpha channel.
    pub alpha: bool,
    /// Optional device-space clip rect `(x0, y0, x1, y1)`.
    pub clip: Option<IRect>,
}

impl Default for RenderArgs {
    fn default() -> Self {
        RenderArgs {
            matrix: Matrix::IDENTITY,
            dpi: None,
            colorspace: Colorspace::Rgb,
            alpha: false,
            clip: None,
        }
    }
}

impl RenderArgs {
    /// The uniform scale this request implies (for the image-only fast path,
    /// which scales the native raster). DPI wins; else the matrix's average
    /// linear magnitude.
    fn scale(&self) -> f64 {
        match self.dpi {
            Some(d) => f64::from(d) / 72.0,
            None => {
                let m = &self.matrix;
                let sx = (m.a * m.a + m.b * m.b).sqrt();
                let sy = (m.c * m.c + m.d * m.d).sqrt();
                ((sx + sy) / 2.0).max(f64::MIN_POSITIVE)
            }
        }
    }

    fn to_options(&self) -> RenderOptions {
        RenderOptions {
            matrix: self.matrix,
            dpi: self.dpi,
            colorspace: self.colorspace,
            alpha: self.alpha,
            clip: self.clip,
        }
    }
}

/// Renders `page` to a [`Pixmap`] for the in-scope image path (PRD §3.3).
///
/// `scale` multiplies the native image resolution (`1.0` = native; `dpi/72` for
/// a DPI request). `alpha` adds an alpha channel (from the image `/SMask`, else
/// fully opaque).
///
/// # Errors
///
/// - [`Error::Unsupported`] for a vector/text page (deferred to M6).
/// - A typed [`Error::Decode`] for an image-only page whose image fails to
///   decode — `get_text` on the same page is unaffected (it never enters here).
pub fn page_get_pixmap(page: &Page, scale: f64, alpha: bool) -> Result<Pixmap> {
    let doc = page.document();
    let dict = page
        .dict()
        .ok_or_else(|| Error::Syntax("page has no dictionary".to_string()))?;
    Ok(getpixmap::page_pixmap(doc, &dict, scale, alpha)?)
}

/// Renders `page` to a [`Pixmap`] under `args` — the full PyMuPDF `get_pixmap`
/// (PRD §8.11). Any page type renders: a single-image page takes the fast image
/// decode path (native raster × scale); every other page (vector / text / mixed)
/// including multi-image scans, is rasterized via [`pdf_render::render_page`] onto
/// a CropBox-sized canvas.
///
/// # Errors
///
/// [`Error::Limit`] for an over-large target; propagated decode / parse errors.
pub fn page_render(page: &Page, args: &RenderArgs) -> Result<Pixmap> {
    let doc = page.document();
    // Image-only fast path: decode the page's image at its native resolution and
    // resample it to the page canvas (the scanned-document optimization). Only
    // used when no clip / Gray-CMYK conversion is requested, so the fast path's
    // RGB raster matches the request.
    if args.clip.is_none() && args.colorspace == Colorspace::Rgb {
        if let Some(dict) = page.dict() {
            // Classification includes multi-strip scans. The native-raster
            // helper returns only the first image, so those pages need the full
            // renderer to apply each placement and preserve the page bounds.
            if let getpixmap::PageClass::ImageOnly { refs } = getpixmap::classify_page(doc, &dict) {
                if let [only] = refs.as_slice() {
                    // The image raster must be re-based onto the page box before
                    // the requested scale applies, else the fast path returns the
                    // image's own resolution instead of the page canvas.
                    if let Some(scale) = page_relative_scale(page, *only, args.scale()) {
                        if let Ok(pix) = getpixmap::page_pixmap(doc, &dict, scale, args.alpha) {
                            return Ok(pix);
                        }
                    }
                }
            }
        }
        // Fall through to the full renderer on any image-only decode failure.
    }
    Ok(render_page(doc, page, &args.to_options())?)
}

/// Re-bases a single-image fast-path scale onto the page CropBox.
///
/// The image-only fast path resamples the image's own raster by one uniform
/// factor, so it reproduces `get_pixmap` only when that image is drawn to fill
/// the CropBox: resampling by `cropbox_pt / native_px` and then by the requested
/// scale yields the page raster (`cropbox × dpi/72`). A different aspect ratio
/// means the image is cropped or letterboxed — a placement this path cannot
/// express — so `None` sends the caller to the full renderer.
fn page_relative_scale(page: &Page, xref: ObjRef, scale: f64) -> Option<f64> {
    let doc = page.document();
    let (nw, nh) = getpixmap::image_native_dims(doc, xref)?;
    let bounds = page.cropbox().normalize();
    let (pw, ph) = (bounds.width(), bounds.height());
    if !(pw > 0.0 && ph > 0.0) {
        return None;
    }
    let sx = pw / f64::from(nw);
    let sy = ph / f64::from(nh);
    if (sx - sy).abs() > 1e-6 * sx.abs().max(sy.abs()) {
        return None;
    }
    Some(scale * sx)
}

/// A recorded, replayable page render — the PyMuPDF `DisplayList` (PRD §8.11).
/// Wraps [`pdf_render::DisplayList`] so the bindings depend only on `pdf-api`.
pub struct DisplayList {
    pub(crate) inner: RenderDisplayList,
    pub(crate) doc: Arc<DocumentStore>,
    pub(crate) text: pdf_text::InterpretResult,
    pub(crate) replay_text: Vec<(usize, std::ops::Range<usize>)>,
    pub(crate) text_resources: Arc<crate::RecordedTextResources>,
    pub(crate) replay_images: Vec<Option<usize>>,
    pub(crate) cropbox: pdf_core::geom::Rect,
    pub(crate) rotation: i32,
}

impl DisplayList {
    /// Builds text from the owned semantic recording, not the live page.
    #[must_use]
    pub fn get_textpage(&self, flags: u32) -> pdf_text::TextPage {
        pdf_text::textpage_from_glyphs_flagged(
            &self.text.glyphs,
            &self.text.images,
            self.cropbox,
            self.rotation,
            Some(self.cropbox),
            flags,
        )
    }

    /// Builds an appended text segment in an existing target's device space.
    #[must_use]
    pub fn get_textpage_transformed(
        &self,
        flags: u32,
        matrix: pdf_core::geom::Matrix,
        target: pdf_core::geom::Rect,
    ) -> pdf_text::TextPage {
        pdf_text::textpage_from_glyphs_transformed(
            &self.text.glyphs,
            &self.text.images,
            self.cropbox,
            self.rotation,
            matrix,
            target,
            flags,
        )
    }

    /// Exact image placement matrices for a newly transformed append segment.
    #[must_use]
    pub fn text_image_transforms(
        &self,
        matrix: pdf_core::geom::Matrix,
    ) -> std::collections::HashMap<String, pdf_core::geom::Matrix> {
        let p = pdf_text::page_transform(self.cropbox, self.rotation) * matrix;
        let flip = pdf_core::geom::Matrix::new(1.0, 0.0, 0.0, -1.0, 0.0, 1.0);
        self.text
            .images
            .iter()
            .filter_map(|image| {
                image
                    .name
                    .as_ref()
                    .map(|name| (name.to_string(), flip * image.ctm * p))
            })
            .collect()
    }

    /// Owned image payloads remain valid after edits or source closure.
    #[must_use]
    pub fn text_resources(&self) -> Arc<crate::RecordedTextResources> {
        self.text_resources.clone()
    }

    /// The number of recorded drawcalls (diagnostic).
    #[must_use]
    pub fn len(&self) -> usize {
        self.inner.len()
    }

    /// Whether the list recorded no drawcalls.
    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.inner.is_empty()
    }

    /// The display list's source rect (the page CropBox), `(x0, y0, x1, y1)`.
    #[must_use]
    pub fn rect(&self) -> (f64, f64, f64, f64) {
        let r = self.inner.rect();
        (r.x0, r.y0, r.x1, r.y1)
    }

    /// Replays the recorded drawcalls into a [`Pixmap`] under `args` (PyMuPDF
    /// `DisplayList.get_pixmap`).
    ///
    /// # Errors
    ///
    /// Propagates render / decode errors.
    pub fn get_pixmap(&self, args: &RenderArgs) -> Result<Pixmap> {
        Ok(self.inner.get_pixmap(&self.doc, &args.to_options())?)
    }
}

/// Records `page`'s ordered drawcall stream into a [`DisplayList`] (PyMuPDF
/// `Page.get_displaylist`).
///
/// # Errors
/// Propagates resource snapshot lock errors.
pub fn page_get_displaylist(page: &Page) -> Result<DisplayList> {
    page_get_displaylist_with_annots(page, true)
}

/// Records a snapshot with optional visible annotation appearances.
///
/// # Errors
/// Propagates resource snapshot lock errors.
pub fn page_get_displaylist_with_annots(page: &Page, annots: bool) -> Result<DisplayList> {
    let doc = Arc::new(page.document().snapshot()?);
    let page = Page::new(Arc::clone(&doc), page.number(), page.obj_ref());
    let recording = crate::paint_profile::page_dict_with_effective_resources(&page).map(|dict| {
        pdf_text::ContentInterpreter::new(&doc).run_page_recorded_with_annots(&dict, annots)
    });
    let (text, ops, image_ops, color_spaces, text_ops) = match recording {
        Some(recording) => (
            recording.content,
            recording.ops,
            recording.image_ops,
            recording.image_color_spaces,
            recording.text_ops,
        ),
        None => (
            pdf_text::InterpretResult::default(),
            Vec::new(),
            Vec::new(),
            Vec::new(),
            Vec::new(),
        ),
    };
    let text_resources =
        crate::RecordedTextResources::capture(&doc, &ops, &image_ops, &color_spaces);
    let cropbox = page.cropbox();
    let rotation = page.rotation();
    // Retain the already-built identity map; allocate no per-operation callback sidecar.
    let replay_images = image_ops;
    let inner = RenderDisplayList::from_ops(ops, cropbox, rotation);
    Ok(DisplayList {
        inner,
        doc,
        text,
        text_resources,
        replay_images,
        replay_text: text_ops,
        cropbox,
        rotation,
    })
}

/// Whether `page` is an image-only page (in scope for `get_pixmap`, PRD §3.3).
#[must_use]
pub fn page_is_image_only(page: &Page) -> bool {
    let doc = page.document();
    let Some(dict) = page.dict() else {
        return false;
    };
    matches!(
        getpixmap::classify_page(doc, &dict),
        getpixmap::PageClass::ImageOnly { .. }
    )
}

/// Extracts the image XObject at `xref` from `doc` (PyMuPDF
/// `Document.extract_image`).
///
/// # Errors
///
/// [`Error::Unsupported`] when `xref` is not an image XObject; decode errors
/// propagate.
pub fn document_extract_image(doc: &Arc<DocumentStore>, xref: u32) -> Result<ExtractedImage> {
    Ok(getpixmap::extract_image(doc, xref)?)
}

/// Opens raster `bytes` as an image document (PRD §8.10), sniffing the format.
///
/// # Errors
///
/// [`Error::Unsupported`] for non-image / corrupt input.
pub fn open_image_document(bytes: &[u8]) -> Result<ImageDocument> {
    Ok(imagedoc::open_image_document(bytes, None)?)
}

/// Converts an image input to PDF bytes (PRD §8.10, image inputs only).
///
/// # Errors
///
/// [`Error::Unsupported`] for non-image input (PyMuPDF `PdfUnsupportedError`).
pub fn image_to_pdf(bytes: &[u8]) -> Result<Vec<u8>> {
    Ok(imagedoc::convert_to_pdf(bytes, None)?)
}

/// The header profile of a raster image (PyMuPDF `image_profile` /
/// `Tools.image_profile`), or `None` for empty / unrecognized input.
#[must_use]
pub fn image_profile(bytes: &[u8]) -> Option<ImageProfile> {
    imagedoc::image_profile(bytes)
}

/// A [`Pixmap`] for page `index` of an already-opened image document, by
/// reopening the source bytes (the bindings keep the source for the image-doc
/// handle). Returns the decoded raster directly.
///
/// # Errors
///
/// [`Error::Unsupported`] for a bad format or out-of-range page.
pub fn image_document_page_pixmap(bytes: &[u8], index: usize) -> Result<Pixmap> {
    let doc = imagedoc::open_image_document(bytes, None)?;
    doc.pages
        .get(index)
        .cloned()
        .ok_or_else(|| Error::Unsupported(format!("image page index {index} out of range")))
}

/// The `Limits` used when reopening untrusted image inputs (hard-safe default).
#[must_use]
pub fn default_limits() -> Limits {
    Limits::default()
}

// --- fallible `Pixmap` wrappers (return `pdf_api::Result`) ----------------
//
// `Pixmap`'s own methods return `pdf_image::Result`; the bindings depend only on
// `pdf-api` (PRD §9.1), so these wrappers re-surface them with the unified error.

/// A blank [`Pixmap`] (PyMuPDF `Pixmap(cs, irect)`).
///
/// # Errors
///
/// [`Error::Unsupported`] / [`Error::Limit`] on a bad geometry.
pub fn pixmap_blank(
    width: u32,
    height: u32,
    colorspace: Colorspace,
    alpha: bool,
    fill: u8,
) -> Result<Pixmap> {
    Ok(Pixmap::blank(width, height, colorspace, alpha, fill)?)
}

/// Warps a local pixel-boundary quad `(ul, ur, ll, lr)` into owned pixels.
///
/// # Errors
/// Invalid geometry/storage and the image allocation limit propagate.
pub fn pixmap_warp(pix: &Pixmap, quad: [[f64; 2]; 4], width: u32, height: u32) -> Result<Pixmap> {
    Ok(pdf_image::warp::warp(pix, quad, width, height)?)
}

/// Encodes a [`Pixmap`] in `format` (PyMuPDF `Pixmap.tobytes`).
///
/// # Errors
///
/// [`Error::Unsupported`] for an unknown format; encode errors propagate.
pub fn pixmap_tobytes(pix: &Pixmap, format: &str) -> Result<Vec<u8>> {
    Ok(pix.tobytes(format)?)
}

/// Encodes a [`Pixmap`] in `format` with an explicit JPEG `quality` (PyMuPDF
/// `Pixmap.tobytes(output, jpg_quality)`); `quality` is ignored by non-JPEG
/// formats.
///
/// # Errors
///
/// [`Error::Unsupported`] for an unknown format or an alpha pixmap as JPEG;
/// encode errors propagate.
pub fn pixmap_tobytes_with_quality(pix: &Pixmap, format: &str, quality: u8) -> Result<Vec<u8>> {
    Ok(pix.tobytes_with_quality(format, quality)?)
}

/// Writes a pixel into a [`Pixmap`] (PyMuPDF `Pixmap.set_pixel`).
///
/// # Errors
///
/// [`Error::Unsupported`] for an out-of-range coordinate or wrong arity.
pub fn pixmap_set_pixel(pix: &mut Pixmap, x: u32, y: u32, value: &[u8]) -> Result<()> {
    Ok(pix.set_pixel(x, y, value)?)
}
