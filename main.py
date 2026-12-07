import sys, os, tempfile
import pymupdf as pdf
from PySide6.QtWidgets import *
from PySide6.QtGui import QImage,QPixmap,QAction,QPainter
from PySide6.QtCore import Qt
from PySide6.QtPrintSupport import QPrinter,QPrintDialog

class Studio(QMainWindow):
    def __init__(self):
        super().__init__(); self.doc=None; self.path=None; self.index=0; self.zoom=1.3; self.mode=None; self.dirty=False
        self.setWindowTitle('PDF Studio'); self.resize(1200,800)
        self.setStyleSheet('QMainWindow,QToolBar{background:#f4f7fb} QToolBar{spacing:8px;padding:8px} QListWidget{background:white;border:0;padding:8px} QListWidget::item{padding:10px} QListWidget::item:selected{background:#dbeafe;color:#173d77} QScrollArea{background:#dce3ed;border:0} QToolButton{padding:7px} QToolButton:hover{background:#dbeafe}')
        self.pages=QListWidget(); self.pages.setMaximumWidth(180); self.pages.currentRowChanged.connect(self.go)
        self.image=QLabel(); self.image.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft); self.image.mousePressEvent=self.click_page
        self.scroll=QScrollArea(); self.scroll.setWidget(self.image); self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        split=QSplitter(); split.addWidget(self.pages); split.addWidget(self.scroll); self.setCentralWidget(split)
        bar=self.addToolBar('Reader'); bar.setMovable(False)
        for title,fn,key in [('Open',self.open,'Ctrl+O'),('New',self.new,'Ctrl+N'),('Save',self.save,'Ctrl+S'),('Save as',self.save_as,'Ctrl+Shift+S'),('Previous',lambda:self.go(self.index-1),None),('Next',lambda:self.go(self.index+1),None),('Zoom +',lambda:self.scale(1.2),None),('Zoom −',lambda:self.scale(1/1.2),None),('Search',self.search,'Ctrl+F'),('Print',self.print_doc,'Ctrl+P')]: self.action(bar,title,fn,key)
        for name,items in [('Edit',[('Add text',lambda:self.arm('text')),('Replace text on page',self.replace),('Add image / signature',lambda:self.arm('image')),('Highlight text',lambda:self.mark('highlight')),('Underline text',lambda:self.mark('underline')),('Strike out text',lambda:self.mark('strikeout'))]),('Pages',[('Insert blank page',self.blank),('Delete page',self.delete),('Rotate clockwise',self.rotate),('Move page',self.move),('Merge PDF',self.merge),('Extract page range',self.extract)]),('Export & Security',[('Export page PNG',self.export),('Save encrypted copy',self.encrypt)])]:
            menu=self.menuBar().addMenu(name)
            for title,fn in items:self.action(menu,title,fn)
        self.statusBar().showMessage('Open a PDF or create a new document.')
    def action(self,parent,title,fn,key=None):
        a=QAction(title,self); a.triggered.connect(lambda checked=False:self.safe(fn)); parent.addAction(a)
        if key:a.setShortcut(key)
    def safe(self,fn):
        try:fn()
        except Exception as e:QMessageBox.critical(self,'PDF Studio',str(e))
    def confirm(self):
        if not self.dirty:return True
        ans=QMessageBox.question(self,'Unsaved changes','Discard unsaved changes?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No); return ans==QMessageBox.StandardButton.Yes
    def closeEvent(self,e):e.accept() if self.confirm() else e.ignore()
    def require(self):
        if self.doc is None:raise ValueError('Open a PDF first.')
        return self.doc[self.index]
    def load(self,d,path=None):
        if self.doc:self.doc.close()
        self.doc=d; self.path=path; self.index=0; self.dirty=False; self.mode=None; self.refresh()
    def open(self):
        if not self.confirm():return
        path,_=QFileDialog.getOpenFileName(self,'Open PDF','','PDF (*.pdf)')
        if not path:return
        d=pdf.open(path)
        if d.needs_pass:
            pw,ok=QInputDialog.getText(self,'Password','PDF password',QLineEdit.EchoMode.Password)
            if not ok or not d.authenticate(pw):d.close(); return
        self.load(d,path)
    def new(self):
        if self.confirm():
            d=pdf.open(); d.new_page(); self.load(d); self.dirty=True
    def refresh(self):
        self.pages.blockSignals(True); self.pages.clear(); self.pages.addItems([f'Page {i+1}' for i in range(len(self.doc))]); self.pages.setCurrentRow(self.index); self.pages.blockSignals(False); self.render()
    def render(self):
        p=self.require(); pix=p.get_pixmap(matrix=pdf.Matrix(self.zoom,self.zoom),alpha=False); im=QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format.Format_RGB888).copy(); self.image.setPixmap(QPixmap.fromImage(im)); self.image.resize(im.size()); self.statusBar().showMessage(f'Page {self.index+1} / {len(self.doc)}   |   {self.zoom:.0%}'+('   |   Unsaved changes' if self.dirty else '')); self.setWindowTitle('PDF Studio — '+(os.path.basename(self.path) if self.path else 'Untitled'))
    def go(self,i):
        if self.doc is not None and 0<=i<len(self.doc):self.index=i; self.pages.setCurrentRow(i); self.render()
    def scale(self,k):self.require(); self.zoom=max(.3,min(4,self.zoom*k)); self.render()
    def changed(self):self.dirty=True; self.refresh()
    def save(self):
        self.require()
        if not self.path:return self.save_as()
        # Incremental save preserves encryption and avoids replacing an open file.
        if not self.doc.can_save_incrementally():return self.save_as()
        self.doc.saveIncr(); self.dirty=False; self.render()
    def save_as(self):
        self.require(); path,_=QFileDialog.getSaveFileName(self,'Save PDF','','PDF (*.pdf)')
        if not path:return
        if not path.lower().endswith('.pdf'):path+='.pdf'
        if self.path and os.path.abspath(path)==os.path.abspath(self.path):raise ValueError('Choose a different filename or use Save.')
        self.doc.save(path,garbage=4,deflate=True,encryption=pdf.PDF_ENCRYPT_KEEP); self.dirty=False; self.render()
    def arm(self,mode):self.require(); self.mode=mode; self.statusBar().showMessage('Click on the page to place '+mode)
    def click_page(self,event):self.safe(lambda:self.place(event))
    def place(self,event):
        if not self.mode:return
        p=self.require(); pt=pdf.Point(event.position().x()/self.zoom,event.position().y()/self.zoom)*p.derotation_matrix; mode=self.mode; self.mode=None
        if mode=='text':
            s,ok=QInputDialog.getText(self,'Insert text','Text (Latin characters):');
            if not ok or not s:return
            size,ok=QInputDialog.getInt(self,'Font size','Points',12,6,96)
            if not ok:return
            p.insert_text(pt,s,fontsize=size)
        else:
            path,_=QFileDialog.getOpenFileName(self,'Insert image','','Images (*.png *.jpg *.jpeg)')
            if not path:return
            p.insert_image(pdf.Rect(pt.x,pt.y,pt.x+150,pt.y+75),filename=path)
        self.changed()
    def query(self):return QInputDialog.getText(self,'Find text','Text to find:')
    def search(self):
        self.require(); s,ok=self.query()
        if not ok or not s:return
        hits=[i for i,p in enumerate(self.doc) if p.search_for(s)]
        if hits:self.go(next((i for i in hits if i>self.index),hits[0])); self.statusBar().showMessage('Matches on pages: '+', '.join(str(i+1) for i in hits))
        else:QMessageBox.information(self,'Search','No matches.')
    def mark(self,kind):
        p=self.require(); s,ok=self.query()
        if ok and s:
            hits=p.search_for(s,quads=True)
            if hits:getattr(p,'add_'+kind+'_annot')(hits); self.changed()
    def replace(self):
        p=self.require(); s,ok=self.query()
        if not ok or not s:return
        hits=p.search_for(s)
        if not hits:return
        t,ok=QInputDialog.getText(self,'Replacement','New text (Latin characters):')
        if not ok:return
        if QMessageBox.question(self,'Replace','Replace all matches on this page? Original formatting may change.')!=QMessageBox.StandardButton.Yes:return
        for r in hits:p.add_redact_annot(r,text=t,fontsize=min(11,r.height*.7),fill=(1,1,1))
        p.apply_redactions(images=0,graphics=0); self.changed()
    def blank(self):self.require(); self.doc.new_page(pno=self.index+1); self.index+=1; self.changed()
    def delete(self):
        self.require()
        if len(self.doc)==1:raise ValueError('Cannot delete the last page.')
        if QMessageBox.question(self,'Delete','Delete current page?')==QMessageBox.StandardButton.Yes:self.doc.delete_page(self.index); self.index=min(self.index,len(self.doc)-1); self.changed()
    def rotate(self):p=self.require(); p.set_rotation((p.rotation+90)%360); self.changed()
    def move(self):
        self.require(); n,ok=QInputDialog.getInt(self,'Move page','New page position',self.index+1,1,len(self.doc))
        if ok and n-1!=self.index:
            order=list(range(len(self.doc))); order.insert(n-1,order.pop(self.index)); self.doc.select(order); self.index=n-1; self.changed()
    def merge(self):
        self.require(); paths,_=QFileDialog.getOpenFileNames(self,'Append PDFs','','PDF (*.pdf)')
        for path in paths:
            with pdf.open(path) as d:
                if d.needs_pass:raise ValueError('Unlock input PDF before merging.')
                self.doc.insert_pdf(d); self.changed()
    def extract(self):
        self.require(); a,ok=QInputDialog.getInt(self,'Extract','First page',1,1,len(self.doc))
        if not ok:return
        b,ok=QInputDialog.getInt(self,'Extract','Last page',a,a,len(self.doc))
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,'Extract to','','PDF (*.pdf)')
        if path:
            with pdf.open() as d:d.insert_pdf(self.doc,from_page=a-1,to_page=b-1); d.save(path)
    def export(self):
        p=self.require(); path,_=QFileDialog.getSaveFileName(self,'Export page','','PNG (*.png)')
        if path:p.get_pixmap(matrix=pdf.Matrix(2,2)).save(path)
    def encrypt(self):
        self.require(); pw,ok=QInputDialog.getText(self,'Encrypt','Password',QLineEdit.EchoMode.Password)
        if not ok or not pw:return
        path,_=QFileDialog.getSaveFileName(self,'Encrypted copy','','PDF (*.pdf)')
        if path:self.doc.save(path,encryption=pdf.PDF_ENCRYPT_AES_256,owner_pw=pw,user_pw=pw)
    def print_doc(self):
        self.require(); printer=QPrinter(QPrinter.PrinterMode.HighResolution)
        if QPrintDialog(printer,self).exec()!=QDialog.DialogCode.Accepted:return
        painter=QPainter(printer)
        try:
            for i,p in enumerate(self.doc):
                if i:printer.newPage()
                pix=p.get_pixmap(matrix=pdf.Matrix(2,2),alpha=False); im=QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format.Format_RGB888); rect=painter.viewport(); size=im.size(); size.scale(rect.size(),Qt.AspectRatioMode.KeepAspectRatio); painter.drawImage(0,0,im.scaled(size,Qt.AspectRatioMode.KeepAspectRatio))
        finally:painter.end()
if __name__=='__main__':
    app=QApplication(sys.argv); app.setStyle('Fusion'); w=Studio(); w.show(); sys.exit(app.exec())
