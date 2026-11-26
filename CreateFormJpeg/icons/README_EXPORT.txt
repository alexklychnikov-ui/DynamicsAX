Выгрузка иконок NormalImage (EmbeddedResource) для CreateFormJpeg

1) На клиенте AX (DEV) создай Job и вставь код из:
   CreateFormJpeg\jobs\ExportEmbeddedImages.xpp

2) exportMode:
   0 = все ресурсы Ax32 (долго) → icons\all\
   1 = purchtable_normalimage_ids.txt
   2 = CUS Forms DFT+ListPage → unique NormalImage (рекомендуется)
       + cus_dft_listpage_ids.txt

3) Результат: CreateFormJpeg\icons\<NormalImageId>.png
   CreateFormJpeg/render_ax.py подхватывает их в ActionPane toolbar.

Источник: Image::loadResource(id) из Ax32.exe.
