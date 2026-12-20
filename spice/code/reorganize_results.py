import os
import shutil
from pathlib import Path

def reorganize_topogen_results():
    base_dir = Path("e:/00 我的科研/09 2026ICML_TopoGen/TopoGen_v2/outputs/spice")
    target_base = base_dir / "TopoGen"
    
    # Create target base directory
    target_base.mkdir(parents=True, exist_ok=True)
    
    print(f"Reorganizing TopoGen results in {base_dir}...")
    
    # Iterate through test1 to test30
    for i in range(1, 31):
        test_folder_name = f"test{i}"
        src_test_dir = base_dir / test_folder_name
        
        if not src_test_dir.exists() or not src_test_dir.is_dir():
            continue
            
        dest_test_dir = target_base / test_folder_name
        dest_test_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Handle Image results (outputs/spice/testX/image/)
        src_image_dir = src_test_dir / "image"
        dest_image_dir = dest_test_dir / "image"
        
        if src_image_dir.exists() and src_image_dir.is_dir():
            dest_image_dir.mkdir(parents=True, exist_ok=True)
            for item in src_image_dir.iterdir():
                if item.is_file():
                    shutil.move(str(item), str(dest_image_dir / item.name))
            print(f"  [{test_folder_name}] Moved image files.")
            # Remove empty src image dir
            try:
                src_image_dir.rmdir()
            except OSError:
                pass
        
        # 2. Handle Text results (outputs/spice/testX/ root files)
        dest_text_dir = dest_test_dir / "text"
        dest_text_dir.mkdir(parents=True, exist_ok=True)
        
        files_moved = 0
        for item in src_test_dir.iterdir():
            if item.is_file():
                shutil.move(str(item), str(dest_text_dir / item.name))
                files_moved += 1
        
        if files_moved > 0:
            print(f"  [{test_folder_name}] Moved {files_moved} text files to {dest_text_dir.name}.")
        
        # 3. Cleanup original testX dir if empty
        try:
            # Check if there are any remaining subdirs (though we moved 'image')
            remaining = list(src_test_dir.iterdir())
            if not remaining:
                src_test_dir.rmdir()
                print(f"  [{test_folder_name}] Cleaned up original directory.")
            else:
                print(f"  [{test_folder_name}] Original directory not empty: {remaining}")
        except OSError as e:
            print(f"  [{test_folder_name}] Could not remove original directory: {e}")

if __name__ == "__main__":
    reorganize_topogen_results()
    print("Reorganization complete.")
