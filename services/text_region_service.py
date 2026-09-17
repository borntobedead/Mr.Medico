from typing import List
from services.ocr.base import TextRegion, ReconstructedLine, BoundingBox

class TextRegionService:
    @classmethod
    def reconstruct_lines(cls, text_regions: List[TextRegion], 
                          vertical_overlap_threshold: float = 0.5,
                          max_horizontal_gap: float = 0.05) -> List[ReconstructedLine]:
        """Groups words into lines by vertical overlap + horizontal proximity."""
        if not text_regions:
            return []
            
        sorted_regions = sorted(text_regions, key=lambda r: r.bounding_box.y)
        lines: List[List[TextRegion]] = []
        
        for region in sorted_regions:
            added_to_line = False
            for line_words in lines:
                last_word = line_words[-1]
                overlap = region.bounding_box.vertical_overlap(last_word.bounding_box)
                if overlap >= vertical_overlap_threshold:
                    line_words.append(region)
                    added_to_line = True
                    break
                    
            if not added_to_line:
                lines.append([region])
                
        reconstructed_lines = []
        for line_words in lines:
            line_words.sort(key=lambda w: w.bounding_box.x)
            
            text = " ".join([w.text for w in line_words])
            merged_box = line_words[0].bounding_box
            conf_sum = line_words[0].confidence
            
            for word in line_words[1:]:
                merged_box = merged_box.merge(word.bounding_box)
                conf_sum += word.confidence
                
            avg_conf = conf_sum / len(line_words)
            
            reconstructed_lines.append(ReconstructedLine(
                text=text,
                bounding_box=merged_box,
                words=line_words,
                avg_confidence=avg_conf
            ))
            
        return reconstructed_lines
    
    @classmethod
    def find_small_text_regions(cls, lines: List[ReconstructedLine],
                                 small_threshold: float = 0.02,
                                 low_confidence_threshold: float = 0.7) -> List[ReconstructedLine]:
        """Returns lines where bbox height < threshold or avg_confidence < threshold."""
        return [
            line for line in lines 
            if line.bounding_box.height < small_threshold or line.avg_confidence < low_confidence_threshold
        ]
    
    @classmethod
    def merge_nearby_words(cls, regions: List[TextRegion], 
                            max_gap: float = 0.03) -> List[TextRegion]:
        """Merges adjacent words on the same line into phrases."""
        if not regions:
            return []
            
        lines = cls.reconstruct_lines(regions, vertical_overlap_threshold=0.5)
        
        merged_regions = []
        for line in lines:
            words = line.words
            if not words:
                continue
                
            current_merged = words[0]
            
            for next_word in words[1:]:
                gap = current_merged.bounding_box.horizontal_gap(next_word.bounding_box)
                
                if gap <= max_gap:
                    new_text = current_merged.text + " " + next_word.text
                    new_bbox = current_merged.bounding_box.merge(next_word.bounding_box)
                    new_conf = (current_merged.confidence + next_word.confidence) / 2
                    
                    current_merged = TextRegion(
                        text=new_text,
                        bounding_box=new_bbox,
                        confidence=new_conf,
                        language=current_merged.language
                    )
                else:
                    merged_regions.append(current_merged)
                    current_merged = next_word
                    
            merged_regions.append(current_merged)
            
        return merged_regions
