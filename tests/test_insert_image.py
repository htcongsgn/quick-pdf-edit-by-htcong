"""Run with python -m unittest discover -s tests -v."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pymupdf
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtGui import QImage, QColor, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from main import MainWindow
from image_insert import InsertImageDialog, load_image, image_bytes, MM
from pdf_engine import ImageOperation, PdfEngine

APP = QApplication.instance() or QApplication([])


class ImageTest(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.src = self.root / 'mẫu.pdf'
        self.dst = self.root / 'bản mới.pdf'
        self.img = self.root / 'ảnh.png'
        with pymupdf.open() as doc:
            doc.new_page(width=400,height=500).insert_text((50,60),'HELLO',fontsize=12)
            doc.new_page(width=400,height=500)
            doc.save(self.src)
        self.data = self.src.read_bytes()
        self.e = PdfEngine()
        self.addCleanup(self.e.close)
        self.e.open(self.src)
        img = QImage(100,40,QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.fillRect(0,0,30,40,QColor('red'))
        p.fillRect(70,0,30,40,QColor('blue'))
        p.end()
        self.assertTrue(img.save(str(self.img)))
        self.op = ImageOperation(0,(20,90,120,130),image_bytes(img,False))

    def test_rotations_crops_and_alpha(self):
        for angle in (0,90,180,270):
            with self.subTest(angle=angle):
                path = self.root / f'{angle}.pdf'
                with pymupdf.open() as d:
                    page = d.new_page(width=400,height=500)
                    page.draw_rect(page.rect, fill=(0,1,0))
                    page.set_cropbox(pymupdf.Rect(30,50,330,450))
                    page.set_rotation(angle)
                    d.save(path)
                self.e.open(path)
                self.e.commit_image(self.op)
                self.e.save(self.dst)
                with pymupdf.open(self.dst) as d:
                    page = d[0]
                    self.assertEqual(page.rotation,angle)
                    self.assertEqual(page.cropbox,pymupdf.Rect(30,50,330,450))
                    pix = page.get_pixmap()
                    self.assertEqual(pix.pixel(28,110),(255,0,0))
                    self.assertEqual(pix.pixel(70,110),(0,255,0))
                    self.assertEqual(pix.pixel(110,110),(0,0,255))
                    self.assertEqual(pix.pixel(18,110),(0,255,0))

    def test_scan(self):
        with pymupdf.open() as doc:
            page=doc.new_page()
            page.insert_image(page.rect,stream=self.op.data)
            doc.save(self.dst)
        self.e.open(self.dst)
        self.e.commit_image(self.op)
        self.assertEqual(len(self.e.doc[0].get_image_info()),2)

    def test_formats_and_invalid_input(self):
        for ext in ('png','jpg','jpeg','bmp','webp'):
            with self.subTest(ext=ext):
                path=self.img.with_suffix('.'+ext)
                image=load_image(str(self.img))
                self.assertTrue(image.save(str(path)))
                data=image_bytes(load_image(str(path)),ext in ('jpg','jpeg'))
                self.e.commit_image(ImageOperation(1,self.op.bbox,data))
                self.assertGreater(self.e.doc[1].get_pixmap().pixel(26,105)[0],220)
                self.e.undo()
        self.img.write_bytes(b'bad image')
        with self.assertRaises(ValueError):
            load_image(str(self.img))

    def test_history_text_and_image(self):
        self.e.commit_image(self.op)
        self.img.unlink()
        span=self.e.find_span_at_point(0,55,55)
        op=self.e.make_operation(span,'WORLD')
        self.assertGreater(self.e.render_page(0,1,op).pixel(28,110)[0],240)
        self.e.commit(op)
        self.e.commit_image(ImageOperation(1,self.op.bbox,self.op.data))
        self.assertIn('WORLD',self.e.doc[0].get_text())
        self.assertTrue(self.e.undo())
        self.assertFalse(self.e.doc[1].get_images())
        self.e.undo()
        self.assertIn('HELLO',self.e.doc[0].get_text())
        self.e.undo()
        self.assertFalse(self.e.doc[0].get_images())
        for _ in range(3):
            self.assertTrue(self.e.redo())
        self.e.save(self.dst)
        self.assertEqual(self.data,self.src.read_bytes())
        with pymupdf.open(self.dst) as d:
            self.assertIn('WORLD',d[0].get_text())
            self.assertEqual(d[0].get_pixmap().pixel(25,100),(255,0,0))
            self.assertEqual(d[1].get_pixmap().pixel(105,100),(0,0,255))
        self.assertEqual(len(self.e.find_exact_text('WORLD')),1)

    def test_failure_preserves_history_and_source(self):
        self.e.commit_image(self.op)
        self.e.undo()
        with self.assertRaises(Exception):
            self.e.commit_image(ImageOperation(0,self.op.bbox,b'not an image'))
        with self.assertRaises(ValueError):
            self.e.commit_image(ImageOperation(0,(-10,0,45,90),self.op.data))
        self.assertFalse(self.e.operations)
        self.assertTrue(self.e.redo())
        self.assertTrue(self.e.doc[0].get_images())
        with self.assertRaises(ValueError):
            self.e.save(self.src)
        self.assertEqual(self.src.read_bytes(),self.data)

    def test_drag_zoom_keyboard_and_rotation(self):
        d=InsertImageDialog(self.e,0,str(self.img))
        self.addCleanup(d.close)
        d.show()
        QTest.qWait(70)
        c=d.canvas
        w=c.frame.width()
        before=c.frame.center()
        pt=c.screen_frame().center().toPoint()
        left=Qt.MouseButton.LeftButton
        QTest.mousePress(c,left,pos=pt)
        QTest.mouseMove(c,pt+QPoint(20,20))
        QTest.mouseRelease(c,left,pos=pt+QPoint(20,20))
        self.assertGreater(c.frame.center().x(),before.x())
        pt=c.corners()[2].toPoint()
        anchor=c.frame.topLeft()
        QTest.mousePress(c,left,pos=pt)
        QTest.mouseMove(c,pt+QPoint(40,20))
        QTest.mouseRelease(c,left,pos=pt+QPoint(40,20))
        self.assertEqual(anchor,c.frame.topLeft())
        self.assertGreater(c.frame.width(),w)
        self.assertAlmostEqual(c.frame.height()/c.frame.width(),.4)
        x=c.frame.x()
        QTest.keyClick(c,Qt.Key.Key_Right)
        self.assertAlmostEqual(c.frame.x(),x+.5)
        d.width_mm.setValue(35.)
        self.assertAlmostEqual(c.frame.width()*MM,35.)
        rect=d.operation().bbox
        d.scale(1.25)
        self.assertEqual(d.operation().bbox,rect)
        d.rotate()
        self.assertAlmostEqual(c.frame.height()/c.frame.width(),2.5)
        c.place(5000,5000,40)
        self.assertAlmostEqual(c.frame.right(),400.)
        self.assertAlmostEqual(c.frame.bottom(),500.)
        self.e.commit_image(d.operation())
        self.assertEqual(self.e.doc[0].get_pixmap().pixel(385,405),(255,0,0))

    def test_toolbar_and_cancel(self):
        window=MainWindow()
        self.addCleanup(window.close)
        self.assertFalse(window.act_image.isEnabled())
        window.engine.open(self.src)
        window.render_committed()
        window.next_page()
        self.assertTrue(window.act_image.isEnabled())
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(self.img),'PNG')):
            QTimer.singleShot(60,lambda: APP.activeModalWidget().reject())
            window.act_image.trigger()
            self.assertFalse(window.engine.operations)
            QTimer.singleShot(60,lambda: APP.activeModalWidget().apply_button.click())
            window.act_image.trigger()
        self.assertEqual(len(window.engine.operations),1)
        self.assertTrue(window.engine.doc[1].get_images())
        self.assertFalse(window.engine.doc[0].get_images())
        window.act_undo.trigger()
        self.assertFalse(window.engine.doc[1].get_images())
        window.act_redo.trigger()
        self.assertTrue(window.engine.doc[1].get_images())

    def test_saved_pdf_in_page_tools(self):
        self.e.commit_image(self.op)
        self.e.save(self.dst)
        out = self.root/'selected.pdf'
        self.e.extract_pages(str(self.dst), [1], str(out))
        merged = self.root/'merged.pdf'
        self.e.merge_files([str(self.src), str(out)],str(merged))
        organized = self.root/'organized.pdf'
        self.e.organize_pages([dict(source_path=str(merged), page_index=2, rotation_delta=90)], str(organized))
        with pymupdf.open(organized) as d:
            self.assertEqual(len(d),1)
            self.assertEqual(d[0].rotation,90)
            self.assertTrue(d[0].get_images())
            self.assertIn('HELLO',d[0].get_text())
