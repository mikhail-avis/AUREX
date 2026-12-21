"""Native token admission; no text-length estimate or implicit truncation."""
from dataclasses import dataclass

class AdmissionRejected(ValueError): pass

def _int(value,low,high):
    return type(value) is int and low<=value<=high

@dataclass(frozen=True)
class Calibration:
    runtime: str
    context: int
    overhead: int
    minimum_delta: int=0
    def __post_init__(self):
        if not isinstance(self.runtime,str) or not self.runtime or not _int(self.context,128,1048576) or not _int(self.overhead,0,64) or not _int(self.minimum_delta,-64,self.overhead):
            raise AdmissionRejected("Invalid native calibration")
    @classmethod
    def from_samples(cls,runtime,context,samples):
        rows=list(samples)
        if not 3<=len(rows)<=32 or len({a for a,b in rows})<3:
            raise AdmissionRejected("At least three distinct native prompt sizes required")
        differences=[]
        for counted,actual in rows:
            if not _int(counted,1,context) or not _int(actual,1,context):
                raise AdmissionRejected("Invalid native token sample")
            differences.append(actual-counted)
        if any(abs(n)>64 for n in differences):
            raise AdmissionRejected("Native token discrepancy exceeds bound")
        return cls(runtime,context,max(0,*differences),min(differences))

@dataclass(frozen=True)
class Admission:
    counted: int
    reserved: int
    output: int

def admit(calibration,runtime,context,counted,output):
    if (type(calibration) is not Calibration or calibration.runtime!=runtime
        or calibration.context!=context or not _int(counted,1,context)
        or not _int(output,1,min(2048,context))):
        raise AdmissionRejected("Missing, invalid or stale native admission evidence")
    reserved=counted+calibration.overhead+output
    if reserved>context:
        raise AdmissionRejected("Context budget exceeded; no truncation")
    return Admission(counted,reserved,output)
